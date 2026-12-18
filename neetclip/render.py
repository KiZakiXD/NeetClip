# NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
"""Render 9:16 clips with burned karaoke captions via ffmpeg."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .signals import Cue, Moment

STYLES = {
    # name: (font size, primary, highlight, outline) ASS colors &HAABBGGRR
    "neetclip": (64, "&H00FFFFFF", "&H0000E5FF", "&H00000000"),
    "impact": (72, "&H00FFFFFF", "&H0000FFFF", "&H00000000"),
    "clean": (52, "&H00FFFFFF", "&H00B3F36A", "&H80000000"),
    "hormozi": (68, "&H0000FFFF", "&H000000FF", "&H00000000"),
    "neon": (66, "&H00FF00FF", "&H0000FFFF", "&H00000000"),
    "mrbeast": (78, "&H00FFFFFF", "&H000000FF", "&H00000000"),
}


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass(moment: Moment, style: str = "neetclip",
              title_seconds: float = 5.0) -> str:
    size, primary, highlight, outline = STYLES.get(style, STYLES["neetclip"])
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour,"
        " OutlineColour, BackColour, Bold, Alignment, MarginV, Outline, Shadow",
        f"Style: Caption,Arial,{size},{primary},{highlight},{outline},"
        "&H80000000,-1,2,420,4,1",
        f"Style: Title,Arial,76,&H00FFFFFF,&H00FFFFFF,{outline},"
        "&H80000000,-1,8,180,5,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Text",
    ]
    if moment.title:
        title = moment.title.replace("\n", " ")[:90]
        lines.append(
            f"Dialogue: 1,{_ass_time(0)},{_ass_time(title_seconds)},"
            f"Title,{title}")
    for cue in moment.cues:
        start = cue.start - moment.start
        end = cue.end - moment.start
        if end <= 0:
            continue
        words = cue.text.split()
        if not words:
            continue
        # Karaoke: each word lights up in turn.
        span = max(0.4, end - start)
        per = int(span * 100 / len(words))
        karaoke = "".join(f"{{\\kf{per}}}{word} " for word in words).strip()
        lines.append(
            f"Dialogue: 0,{_ass_time(max(0, start))},{_ass_time(end)},"
            f"Caption,{karaoke}")
    return "\n".join(lines) + "\n"


def render_clip(source: str, moment: Moment, out_path: Path,
                style: str = "neetclip", layout: str = "blur", captions: bool = True,
                heading_seconds: float = 5.0) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path = out_path.with_suffix(".ass")
    if captions and (moment.cues or moment.title):
        ass_path.write_text(build_ass(moment, style, heading_seconds), encoding="utf-8")
    else:
        captions = False

    if layout == "crop":
        video = "crop=ih*9/16:ih,scale=1080:1920"
    elif layout == "split":  # facecam band on top, gameplay below
        video = ("split[a][b];[a]crop=iw*0.32:ih*0.42:iw*0.02:ih*0.02,"
                 "scale=1080:760[face];[b]scale=1080:1160:force_original_aspect_ratio=increase,"
                 "crop=1080:1160[game];[face][game]vstack")
    elif layout == "corner":  # gameplay full, facecam box top-right
        video = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,"
                 "crop=1080:1920[bg];[b]crop=iw*0.32:ih*0.42:iw*0.66:ih*0.02,"
                 "scale=420:520[face];[bg][face]overlay=W-w-36:120")
    elif layout == "circle":  # gameplay full, round facecam bottom-left
        video = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,"
                 "crop=1080:1920[bg];[b]crop=ih*0.42:ih*0.42:iw*0.02:ih*0.02,"
                 "scale=440:440,format=yuva420p,"
                 "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                 "a='if(lte(pow(X-220,2)+pow(Y-220,2),pow(218,2)),255,0)'[face];"
                 "[bg][face]overlay=36:H-h-260")
    else:  # blurred fill, whole frame visible
        video = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,"
                 "crop=1080:1920,boxblur=24:2[bg];"
                 "[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    if captions:
        escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
        video += f",ass='{escaped}'"

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{moment.start:.2f}", "-to", f"{moment.end:.2f}",
           "-i", source, "-filter_complex", f"[0:v]{video}[v]",
           "-map", "[v]", "-map", "0:a?",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", str(out_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg render failed: {proc.stderr[-800:]}")
    return out_path


def srt_for(moment: Moment) -> str:
    def stamp(seconds: float) -> str:
        seconds = max(0.0, seconds)
        h, rem = divmod(int(seconds), 3600)
        m, s = divmod(rem, 60)
        ms = int((seconds - int(seconds)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = []
    for i, cue in enumerate(moment.cues, 1):
        blocks.append(
            f"{i}\n{stamp(cue.start - moment.start)} --> "
            f"{stamp(cue.end - moment.start)}\n{cue.text}\n")
    return "\n".join(blocks)


def vtt_for(moment: Moment) -> str:
    def stamp(seconds: float) -> str:
        seconds = max(0.0, seconds)
        h, rem = divmod(int(seconds), 3600)
        m, sec = divmod(rem, 60)
        ms = int((seconds - int(seconds)) * 1000)
        return f"{h:02d}:{m:02d}:{sec:02d}.{ms:03d}"

    blocks = ["WEBVTT\n"]
    for cue in moment.cues:
        blocks.append(
            f"{stamp(cue.start - moment.start)} --> "
            f"{stamp(cue.end - moment.start)}\n{cue.text}\n")
    return "\n".join(blocks)
