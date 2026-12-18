# NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
"""Local panel server. Stdlib only, binds localhost by default."""

from __future__ import annotations

import json
import mimetypes
import os
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import __version__
from .pipeline import DATA, make_clips, rate_clip

PANEL = Path(__file__).resolve().parent.parent / "panel"
JOBS: dict[str, dict] = {}


def _job_runner(job_id: str, payload: dict) -> None:
    job = JOBS[job_id]

    def log(message: str) -> None:
        job["log"].append(message)

    try:
        job["status"] = "running"
        result = make_clips(
            payload["source"], count=int(payload.get("count", 3)),
            min_len=float(payload.get("min", 20)),
            max_len=float(payload.get("max", 60)),
            style=payload.get("style", "neetclip"),
            layout=payload.get("layout", "blur"),
            captions=bool(payload.get("captions", True)),
            mode=payload.get("mode", "balanced"),
            quality=int(payload.get("quality", 1080)),
            section=str(payload.get("section", "")),
            heading=float(payload.get("heading", 5)),
            job_id=job_id, log=log)
        job["result"] = result
        job["status"] = "done"
    except Exception as exc:  # surfaced in the panel, not hidden
        job["status"] = "error"
        job["error"] = str(exc)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path):
        if not path.is_file():
            return self._json({"error": "not found"}, 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("content-type",
                         mimetypes.guess_type(path.name)[0]
                         or "application/octet-stream")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            return self._json({"app": "neetclip", "version": __version__})
        if path.startswith("/api/jobs/"):
            job = JOBS.get(path.split("/")[-1])
            return self._json(job or {"error": "no such job"},
                              200 if job else 404)
        if path.startswith("/clips/"):
            parts = path.split("/")
            if len(parts) == 4:
                return self._file(DATA / "jobs" / parts[2]
                                  / unquote(parts[3]))
            return self._json({"error": "bad path"}, 400)
        name = "index.html" if path == "/" else path.lstrip("/")
        target = (PANEL / name).resolve()
        if PANEL.resolve() in target.parents or target == PANEL.resolve():
            return self._file(target)
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("content-length", 0))
        raw = self.rfile.read(length) if length else b""
        if path == "/api/clip":
            try:
                payload = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                return self._json({"error": "bad json"}, 400)
            if not payload.get("source"):
                return self._json({"error": "source required"}, 400)
            job_id = uuid.uuid4().hex[:10]
            JOBS[job_id] = {"id": job_id, "status": "queued", "log": []}
            threading.Thread(target=_job_runner,
                             args=(job_id, payload), daemon=True).start()
            return self._json({"job": job_id}, 202)
        if path == "/api/rate":
            try:
                payload = json.loads(raw or b"{}")
                return self._json(rate_clip(
                    str(payload["job"]), int(payload["clip"]),
                    int(payload["stars"])))
            except Exception as exc:
                return self._json({"error": str(exc)}, 400)
        if path == "/api/upload":
            name = Path(unquote(self.headers.get("x-filename", "video.mp4"))).name
            upload_dir = DATA / "uploads"
            upload_dir.mkdir(parents=True, exist_ok=True)
            target = upload_dir / f"{uuid.uuid4().hex[:8]}-{name}"
            target.write_bytes(raw)
            return self._json({"source": str(target)})
        return self._json({"error": "not found"}, 404)


def serve(host: str = "127.0.0.1", port: int = 8795) -> None:
    token = os.environ.get("NEETCLIP_HOST")
    host = token or host
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"NeetClip panel http://{host}:{port}")
    server.serve_forever()
