# NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
"""Moment scoring: audio energy, scene cuts, transcript keywords.

Audio-first like the fast clippers: we never decode the whole
video to decide. ffmpeg reports loudness per second and scene
cut timestamps; the transcript (YouTube captions or an SRT/VTT
you drop in) adds keyword hits in Indonesian and English.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from dataclasses import dataclass, field

HYPE_WORDS = {
    # Indonesian streamer / clip culture
    "anjir", "anjay", "gila", "buset", "wkwk", "ngakak", "parah",
    "gokil", "mantap", "gg", "ez", "clutch", "ace", "headshot",
    "kabur", "lari", "awas", "tolong", "mati", "kalah", "menang",
    "jago", "pro", "sultan", "hoki", "sial", "bangke", "anj",
    "wow", "keren", "lucu", "kaget", "serius", "bohong", "rahasia",
    # English
    "wow", "insane", "crazy", "clutch", "ace", "run", "help",
    "dead", "win", "lose", "amazing", "unbelievable", "secret",
    "never", "always", "best", "worst", "first", "finally",
}


@dataclass
class Cue:
    start: float
    end: float
    text: str


@dataclass
class Moment:
    start: float
    end: float
    score: float
    title: str = ""
    hook: str = ""
    reasons: list = field(default_factory=list)
    cues: list = field(default_factory=list)


def parse_subtitles(text: str) -> list[Cue]:
    """Parse SRT or WebVTT into cues."""
    cues: list[Cue] = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    stamp = re.compile(
        r"(\d{1,2}):(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*"
        r"(\d{1,2}):(\d{2}):(\d{2})[.,](\d{3})")
    for block in blocks:
        match = stamp.search(block)
        if not match:
            continue
        g = [int(x) for x in match.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        lines = [ln.strip() for ln in block[match.end():].splitlines()
                 if ln.strip() and not ln.strip().isdigit()]
        body = re.sub(r"<[^>]+>", "", " ".join(lines)).strip()
        if body:
            cues.append(Cue(start, end, body))
    return cues


def keyword_score(text: str) -> tuple[float, list[str]]:
    words = re.findall(r"[a-z]+", text.lower())
    hits = [w for w in words if w in HYPE_WORDS]
    exclaim = text.count("!")
    return min(3.0, len(hits) * 0.7 + exclaim * 0.3), hits


def audio_energy(path: str, window: float = 1.0) -> list[float]:
    """RMS loudness per window via ffmpeg astats, in dBFS-ish units."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", path, "-vn",
         "-af", f"aresample=8000,asetnsamples=n={int(8000 * window)},"
                "astats=metadata=1:reset=1,"
                "ametadata=print:key=lavfi.astats.Overall.RMS_level",
         "-f", "null", "-"],
        capture_output=True, text=True)
    values = []
    for line in proc.stderr.splitlines():
        if "RMS_level=" in line:
            raw = line.rsplit("=", 1)[1].strip()
            try:
                values.append(float(raw))
            except ValueError:
                values.append(-60.0)
    return values


def scene_cuts(path: str, threshold: float = 0.4) -> list[float]:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", path, "-an",
         "-vf", f"select='gt(scene,{threshold})',metadata=print",
         "-f", "null", "-"],
        capture_output=True, text=True)
    cuts = []
    for line in proc.stderr.splitlines():
        match = re.search(r"pts_time:([0-9.]+)", line)
        if match:
            cuts.append(float(match.group(1)))
    return cuts


def duration_of(path: str) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path],
        capture_output=True, text=True)
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0



def _rust_moments(duration, energy, cues, cuts, count, min_len, max_len, mode):
    """Score with the Rust engine when built; None means fall back."""
    binary = os.environ.get("NEETCLIP_CORE") or shutil.which("neetclip-core")
    if not binary:
        candidate = (Path(__file__).resolve().parent.parent
                     / "rust/neetclip-core/target/release/neetclip-core")
        binary = str(candidate) if candidate.exists() else None
    if not binary:
        return None
    cue_hits = []
    for cue in cues:
        value, _ = keyword_score(cue.text)
        if value:
            cue_hits.append(f"{cue.start:.2f}:{value:.2f}")
    payload = "\n".join([
        f"{duration} {count} {min_len} {max_len} {mode}",
        ",".join(f"{v:.1f}" for v in energy),
        ",".join(cue_hits),
        ",".join(f"{c:.2f}" for c in cuts),
    ])
    try:
        proc = subprocess.run([binary], input=payload,
                              capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            return None
        moments = []
        for line in proc.stdout.splitlines():
            start, end, score = (float(x) for x in line.split())
            start, end = _snap_to_sentences(start, end, cues, duration)
            if duration > max_len:
                end = min(end, start + max_len)
            if any(start < m.end and end > m.start for m in moments):
                continue
            moment_cues = [c for c in cues if c.end > start and c.start < end]
            hits = sorted({h for c in moment_cues
                           for h in keyword_score(c.text)[1]})
            reasons = (["keywords: " + ", ".join(hits[:4])] if hits else [])
            moments.append(Moment(start=start, end=end, score=score,
                                  reasons=reasons, cues=moment_cues))
        return moments or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def find_moments(duration: float, energy: list[float],
                 cues: list[Cue], cuts: list[float],
                 count: int = 3, min_len: float = 20,
                 max_len: float = 60, mode: str = "balanced") -> list[Moment]:
    """Score every second, then pick non-overlapping best windows."""
    if duration <= 0:
        return []
    rust = _rust_moments(duration, energy, cues, cuts,
                         count, min_len, max_len, mode)
    if rust is not None:
        return rust
    seconds = int(duration)
    weights = {"balanced": (1.0, 1.0, 1.0), "action": (1.6, 0.5, 1.8),
               "dialogue": (0.5, 1.8, 0.4)}.get(mode, (1.0, 1.0, 1.0))
    w_loud, w_word, w_scene = weights
    score = [0.0] * (seconds + 1)
    reasons: dict[int, list[str]] = {}

    # Loudness jumps against a rolling 2-minute baseline.
    for i, level in enumerate(energy[:seconds]):
        base = energy[max(0, i - 120):i] or [level]
        baseline = sorted(base)[len(base) // 2]
        jump = level - baseline
        if jump > 4:
            score[i] += min(4.0, jump / 3) * w_loud
            reasons.setdefault(i, []).append(f"loudness +{jump:.0f}dB")
        if level > -12:
            score[i] += 0.8

    for cue in cues:
        value, hits = keyword_score(cue.text)
        if value:
            at = min(seconds, int(cue.start))
            score[at] += value * w_word
            if hits:
                reasons.setdefault(at, []).append(
                    "keywords: " + ", ".join(sorted(set(hits))[:4]))

    for cut in cuts:
        at = min(seconds, int(cut))
        score[at] += 0.5 * w_scene

    # Window sums via prefix sums.
    prefix = [0.0]
    for value in score:
        prefix.append(prefix[-1] + value)
    length = max(min_len, min(max_len, duration))
    if duration <= max_len:
        length = duration
    windows = []
    start = 0.0
    while start + length <= duration + 0.5:
        lo, hi = int(start), min(seconds, int(start + length))
        windows.append((prefix[hi] - prefix[lo], start))
        start += 2.0
    windows.sort(reverse=True)

    picked: list[Moment] = []
    for value, start in windows:
        end = min(duration, start + length)
        if any(start < m.end and end > m.start for m in picked):
            continue
        start, end = _snap_to_sentences(start, end, cues, duration)
        if duration > max_len:
            end = min(end, start + max_len)
        if any(start < m.end and end > m.start for m in picked):
            continue
        moment_cues = [c for c in cues if c.end > start and c.start < end]
        picked.append(Moment(
            start=start, end=end, score=round(value, 2),
            reasons=sorted({r for i in range(int(start), int(end))
                            for r in reasons.get(i, [])})[:4],
            cues=moment_cues))
        if len(picked) >= count:
            break
    return sorted(picked, key=lambda m: m.start)


def _snap_to_sentences(start: float, end: float, cues: list[Cue],
                       duration: float) -> tuple[float, float]:
    if not cues:
        return start, end
    starts = [c.start for c in cues if abs(c.start - start) <= 4]
    if starts:
        start = min(starts, key=lambda s: abs(s - start))
    ends = [c.end for c in cues if abs(c.end - end) <= 4]
    if ends:
        end = min(ends, key=lambda e: abs(e - end))
    return max(0.0, start), min(duration, max(end, start + 3))
