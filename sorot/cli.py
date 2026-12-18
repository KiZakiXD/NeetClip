# Sorot — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
import argparse
import json

from .pipeline import make_clips
from .server import serve


def main():
    parser = argparse.ArgumentParser(prog="sorot")
    sub = parser.add_subparsers(dest="cmd", required=True)

    clip = sub.add_parser("clip", help="make clips from a URL or file")
    clip.add_argument("source")
    clip.add_argument("--count", type=int, default=3)
    clip.add_argument("--min", type=float, default=20, dest="min_len")
    clip.add_argument("--max", type=float, default=60, dest="max_len")
    clip.add_argument("--style", default="sorot",
                      choices=["sorot", "impact", "clean", "hormozi", "neon", "mrbeast"])
    clip.add_argument("--layout", default="blur", choices=["blur", "crop", "split", "corner", "circle"])
    clip.add_argument("--no-captions", action="store_true")
    clip.add_argument("--mode", default="balanced",
                      choices=["balanced", "action", "dialogue"])
    clip.add_argument("--quality", type=int, default=1080)
    clip.add_argument("--section", default="",
                      help="only this part, e.g. 00:10:00-00:40:00")
    clip.add_argument("--heading", type=float, default=5)

    web = sub.add_parser("serve", help="run the local panel")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8795)

    args = parser.parse_args()
    print("Sorot — by @kizakixd · github.com/KiZakiXD · "
          "instagram @iamkizakixd · telegram @kizakixd")
    if args.cmd == "serve":
        serve(args.host, args.port)
    else:
        result = make_clips(
            args.source, count=args.count, min_len=args.min_len,
            max_len=args.max_len, style=args.style, layout=args.layout,
            captions=not args.no_captions, mode=args.mode,
            quality=args.quality, section=args.section,
            heading=args.heading, log=lambda m: print(" ", m))
        print(json.dumps(result, indent=2))
