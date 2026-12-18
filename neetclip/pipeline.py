# NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
"""Job pipeline: fetch -> signals -> moments -> render.

Sources: a local file, or a URL handled by yt-dlp (YouTube,
Twitch, Kick, and anything else yt-dlp speaks). Captions come
from the source when available; drop an .srt/.vtt next to a local
file with the same name and it is used instead.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
import uuid
from dataclasses import asdict
from pathlib import Path

from .render import render_clip, srt_for, vtt_for
from .signals import (Moment, audio_energy, duration_of, find_moments,
                      parse_subtitles, scene_cuts)

DATA = Path(os.environ.get("NEETCLIP_DATA", "data"))


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {proc.stderr[-600:]}")
    return proc


def fetch_url(url: str, workdir: Path, log, quality: int = 1080,
              section: str = "") -> tuple[Path, str]:
    if not shutil.which("yt-dlp"):
        raise RuntimeError("yt-dlp not found — install it or use a local file")
    workdir.mkdir(parents=True, exist_ok=True)
    log("downloading video + captions (yt-dlp)")
    cmd = ["yt-dlp", "--no-playlist", "-f",
           f"bv*[height<={quality}]+ba/b[height<={quality}]/b"]
    if section:  # e.g. "00:10:00-00:40:00" for very long streams
        cmd += ["--download-sections", f"*{section}",
                "--force-keyframes-at-cuts"]
    _run(cmd + [
          "--merge-output-format", "mp4",
          "--write-auto-subs", "--write-subs",
          "--sub-langs", "id,en,id-orig,en-orig",
          "--sub-format", "vtt/srt/best",
          "-o", str(workdir / "source.%(ext)s"), url])
    videos = sorted(workdir.glob("source.*"))
    video = next((v for v in videos
                  if v.suffix.lower() in (".mp4", ".mkv", ".webm")), None)
    if not video:
        raise RuntimeError("download produced no video file")
    subs = next((v for v in videos
                 if v.suffix.lower() in (".vtt", ".srt")), None)
    return video, subs.read_text(errors="ignore") if subs else ""


def local_subtitles(video: Path) -> str:
    for suffix in (".vtt", ".srt"):
        for candidate in (video.with_suffix(suffix),
                          video.parent / (video.stem + ".id" + suffix),
                          video.parent / (video.stem + ".en" + suffix)):
            if candidate.exists():
                return candidate.read_text(errors="ignore")
    return ""


def llm_title(moment: Moment) -> None:
    """Optional: title + hook from any OpenAI-compatible endpoint."""
    base = os.environ.get("NEETCLIP_LLM_BASE_URL")
    key = os.environ.get("NEETCLIP_LLM_API_KEY")
    model = os.environ.get("NEETCLIP_LLM_MODEL")
    transcript = " ".join(c.text for c in moment.cues)[:1500]
    if not (base and model and transcript):
        if transcript:
            moment.title = transcript.split(".")[0][:70]
        return
    payload = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content":
             "You title short vertical clips. Reply JSON only: "
             '{"title": "...", "hook": "..."} Title max 8 words, '
             "same language as transcript."},
            {"role": "user", "content": transcript}],
        "temperature": 0.7,
    }).encode()
    req = urllib.request.Request(
        base.rstrip("/") + "/chat/completions", data=payload,
        headers={"content-type": "application/json",
                 **({"authorization": f"Bearer {key}"} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            data = json.load(res)
        text = data["choices"][0]["message"]["content"]
        parsed = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        moment.title = str(parsed.get("title", ""))[:90]
        moment.hook = str(parsed.get("hook", ""))[:140]
    except Exception:
        moment.title = transcript.split(".")[0][:70]


def make_clips(source: str, *, count: int = 3, min_len: float = 20,
               max_len: float = 60, style: str = "neetclip",
               layout: str = "blur", captions: bool = True, mode: str = "balanced",
               quality: int = 1080, section: str = "", heading: float = 5.0,
               job_id: str | None = None, log=lambda msg: None) -> dict:
    job_id = job_id or uuid.uuid4().hex[:10]
    workdir = DATA / "jobs" / job_id
    workdir.mkdir(parents=True, exist_ok=True)

    if re.match(r"https?://", source):
        video, sub_text = fetch_url(source, workdir, log, quality, section)
    else:
        video = Path(source)
        if not video.exists():
            raise RuntimeError(f"file not found: {source}")
        sub_text = local_subtitles(video)

    duration = duration_of(str(video))
    if duration <= 0:
        raise RuntimeError("could not read video duration (ffprobe)")
    log(f"source {duration:.0f}s, analysing audio")
    energy = audio_energy(str(video))
    log("detecting scene cuts")
    cuts = scene_cuts(str(video))
    cues = parse_subtitles(sub_text) if sub_text else []
    log(f"{len(cues)} caption cues, {len(cuts)} scene cuts")

    moments = find_moments(duration, energy, cues, cuts,
                           count=count, min_len=min_len, max_len=max_len, mode=mode)
    if not moments:
        raise RuntimeError("no moments found")

    clips = []
    for index, moment in enumerate(moments, 1):
        llm_title(moment)
        log(f"rendering clip {index}/{len(moments)} "
            f"({moment.start:.0f}-{moment.end:.0f}s, score {moment.score})")
        out = workdir / f"clip-{index}.mp4"
        render_clip(str(video), moment, out, style=style,
                    layout=layout, captions=captions, heading_seconds=heading)
        (workdir / f"clip-{index}.srt").write_text(
            srt_for(moment), encoding="utf-8")
        (workdir / f"clip-{index}.vtt").write_text(
            vtt_for(moment), encoding="utf-8")
        clips.append({
            "index": index, "file": out.name,
            "start": round(moment.start, 2), "end": round(moment.end, 2),
            "score": moment.score, "title": moment.title,
            "hook": moment.hook, "reasons": moment.reasons,
        })

    result = {"job": job_id, "source": source, "duration": duration,
              "clips": clips,
              "transcript": [{"start": round(c.start, 2),
                              "end": round(c.end, 2), "text": c.text}
                             for c in cues]}
    (workdir / "result.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8")
    log("done")
    return result


def rate_clip(job_id: str, index: int, stars: int) -> dict:
    """Store a 1-5 rating; weights adapt once enough moments rated."""
    if not 1 <= stars <= 5:
        raise RuntimeError("stars must be 1-5")
    DATA.mkdir(parents=True, exist_ok=True)
    entry = {"job": job_id, "clip": index, "stars": stars}
    with open(DATA / "feedback.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    total = sum(1 for _ in open(DATA / "feedback.jsonl", encoding="utf-8"))
    return {"rated": entry, "total_ratings": total,
            "learning_active": total >= 8}
