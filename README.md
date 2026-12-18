<p align="center"><img src="brand/logo.svg" width="420" alt="NeetClip"></p>

# NeetClip

Paste a link, get captioned 9:16 clips. Runs on your machine,
no account, no subscription, nothing uploaded.

Built for streamers and editors who clip long VODs: NeetClip scores
every second of a video, picks the moments most likely to land,
and renders vertical clips with karaoke captions and a title.

## Run it

Needs Python 3.10+ and `ffmpeg` on PATH. Links also need
[`yt-dlp`](https://github.com/yt-dlp/yt-dlp).

```bash
git clone https://github.com/KiZakiXD/NeetClip.git
cd NeetClip
python3 -m neetclip serve
```

Panel: http://127.0.0.1:8795 — paste a YouTube / Twitch / Kick
link or pick a local file, set clip count and length, hit
**Make clips**. Clips appear with preview, score, the reasons
that moment won, MP4 and SRT download.

CLI works too:

```bash
python3 -m neetclip clip "https://youtube.com/watch?v=..." --count 3 --min 20 --max 60
python3 -m neetclip clip ./vod.mp4 --style hormozi --layout crop
```

## How it finds moments

Audio first, like the fast clippers — it never decodes the whole
video just to decide:

1. **Loudness jumps** against a rolling two-minute baseline
   (ffmpeg `astats`, one reading per second).
2. **Caption keywords** in Indonesian and English — *anjir,
   gila, clutch, wkwk, insane, run* — from the source captions,
   or an `.srt`/`.vtt` sitting next to your file.
3. **Scene cuts** from ffmpeg scene detection.

Best non-overlapping windows win, snapped to sentence boundaries
inside your min/max length. Moment mix (`balanced`, `action`,
`dialogue`) reweights the signals. Rendering is 1080x1920 with
five layouts — blurred fill, center crop, facecam-top split,
facecam corner, facecam circle — burned karaoke captions in six
styles (`neetclip`, `impact`, `clean`, `hormozi`, `neon`,
`mrbeast`), an opening title (0-60 s), SRT and WebVTT exported
next to each clip.

More of the update set:

- **Very long streams:** clip only a section
  (`--section 00:10:00-00:40:00`) instead of downloading hours.
- **Quality:** 720 / 1080 / 2160 download cap.
- **Transcript explorer** in the panel: search every caption cue
  with its timestamp.
- **Ratings that teach it:** rate clips 1-5 in the panel; ratings
  stay local in `data/feedback.jsonl` and learning switches on
  after eight rated moments.

## Titles with your own AI key (optional)

Without any key the title is the moment's first sentence. Point
it at any OpenAI-compatible endpoint — Ollama, Groq, Gemini
compat, whatever you already use — and it writes a title + hook
in the transcript's language:

```bash
NEETCLIP_LLM_BASE_URL=http://127.0.0.1:11434/v1 \
NEETCLIP_LLM_MODEL=llama3.1 \
python3 -m neetclip serve
```

The model only writes words. It never decides what gets clipped.

## Config

| Variable | Default | What |
|---|---|---|
| `NEETCLIP_DATA` | `./data` | jobs, uploads, rendered clips |
| `NEETCLIP_HOST` | `127.0.0.1` | panel bind host |
| `NEETCLIP_LLM_BASE_URL` | — | OpenAI-compatible base URL |
| `NEETCLIP_LLM_API_KEY` | — | key for that endpoint, if it needs one |
| `NEETCLIP_LLM_MODEL` | — | model name |

## Straight talk about limits

- No speech model is bundled. Captions come from the source
  (YouTube auto-subs id/en) or your own subtitle file. A video
  with no captions still clips by audio + scene, just without
  burned text.
- Link downloads go through yt-dlp at up to 1080p. If a site
  blocks yt-dlp, download the file yourself and clip it locally.
- Rendering is CPU x264. A 60-second clip takes roughly its own
  length on a modest machine, less on a fast one.
- The panel binds localhost. It has no auth — do not expose it
  to the internet as-is.

## Layout

```text
neetclip/signals.py    loudness, scene cuts, keywords, moment picking
rust/neetclip-core/    the same scoring engine in Rust (optional)
neetclip/render.py     9:16 render, ASS karaoke captions, SRT export
neetclip/pipeline.py   fetch (yt-dlp) -> score -> render
neetclip/server.py     local panel server, stdlib only
panel/              the panel UI
tests/              pytest suite (synthetic video included)
```

Zero Python dependencies. MIT license.

## Rust engine

The per-second scoring math also lives in `rust/neetclip-core`, a
365 KB stripped binary with no runtime dependencies. Build it
and NeetClip uses it automatically (Python fallback otherwise):

```bash
cd rust/neetclip-core && cargo build --release
```

A 3-hour VOD scores in milliseconds either way; the Rust path
just keeps the hot loop out of the interpreter.

---

**Maintained by [@kizakixd](https://github.com/KiZakiXD)**

[GitHub](https://github.com/KiZakiXD) ·
[Instagram](https://instagram.com/iamkizakixd) ·
[Telegram](https://t.me/kizakixd)
