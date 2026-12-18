# NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from neetclip.render import build_ass, render_clip, srt_for
from neetclip.signals import Cue, Moment, find_moments, keyword_score, parse_subtitles

SRT = """1
00:00:01,000 --> 00:00:03,000
halo semua balik lagi

2
00:00:31,000 --> 00:00:34,000
anjir gila banget ini clutch!
"""


def test_parse_and_keywords():
    cues = parse_subtitles(SRT)
    assert len(cues) == 2 and cues[1].start == 31
    score, hits = keyword_score(cues[1].text)
    assert score > 1 and "clutch" in hits


def test_moments_pick_loud_keyword_window():
    energy = [-40.0] * 90
    for i in range(30, 40):
        energy[i] = -8.0
    cues = parse_subtitles(SRT)
    moments = find_moments(90, energy, cues, [32.0], count=2,
                           min_len=20, max_len=30)
    assert moments
    assert any(m.start <= 32 <= m.end for m in moments)


def test_ass_and_srt():
    moment = Moment(30, 50, 5, title="Clutch gila",
                    cues=[Cue(31, 34, "anjir gila banget")])
    ass = build_ass(moment)
    assert "Clutch gila" in ass and "\\kf" in ass
    assert "00:00:01,000" in srt_for(moment)


def test_render_real_clip(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=8",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
         "-shortest", "-pix_fmt", "yuv420p", str(src)], check=True)
    moment = Moment(1, 6, 5, title="Test clip",
                    cues=[Cue(2, 4, "halo dunia")])
    out = render_clip(str(src), moment, tmp_path / "clip.mp4")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True)
    assert probe.stdout.strip() == "1080,1920"
