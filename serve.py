#!/usr/bin/env python3
"""Small HTTP server for the rendered dashboard.png / preview.

One-machine setup: `serve.py --host <LAN IP> --render-every 15m` renders on a
timer in the background and serves the result; nothing else to run.
Two-machine setup: render elsewhere, copy the PNG into DASHBOARD_OUTPUT_DIR,
and run serve.py without --render-every.


Binds to 127.0.0.1 by default; pass --host <LAN IP> to serve the tablet on the
home network. DASHBOARD_TOKEN must be set: requests need `Authorization: Bearer
<secret>` (the tablet) or `?token=<secret>` (a browser). Without a token the
server refuses to start rather than serve the dashboard to anyone.
"""
from __future__ import annotations

import argparse
import hmac
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = Path(os.environ.get("DASHBOARD_OUTPUT_DIR") or ROOT / "output")
TOKEN = (os.environ.get("DASHBOARD_TOKEN") or "").strip()


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "dashboard"
    sys_version = ""

    def _authorized(self) -> bool:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        q_tok = (qs.get("token") or [""])[0]
        auth = self.headers.get("Authorization", "")
        b_tok = auth[7:].strip() if auth.startswith("Bearer ") else ""
        return hmac.compare_digest(q_tok, TOKEN) or hmac.compare_digest(b_tok, TOKEN)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # Never log the query string: it may carry the token.
        path = urllib.parse.urlparse(self.path).path
        print(f"{self.address_string()} {self.command} {path} {args[1] if len(args) > 1 else ''}", flush=True)

    def _serve_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_error(404, "Not rendered yet. Run ./render.py first.")
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if not self._authorized():
            self.send_error(401, "Unauthorized")
            return
        route = urllib.parse.urlparse(self.path).path
        if route in ("/", "/dashboard.png"):
            self._serve_file(OUTPUT_DIR / "dashboard.png", "image/png")
        elif route in ("/preview", "/dashboard.html"):
            self._serve_file(OUTPUT_DIR / "dashboard.html", "text/html; charset=utf-8")
        elif route == "/tablet":
            import json

            body = json.dumps(TABLET).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif route == "/interval":
            # Wake interval for the tablet, editable on this host without
            # touching the tablet. The tablet validates the range itself.
            f = OUTPUT_DIR / "interval.txt"
            try:
                body = f"{int(f.read_text().strip())}\n".encode()
            except (OSError, ValueError):
                self.send_error(404, "No interval set")
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif route == "/health":
            png = OUTPUT_DIR / "dashboard.png"
            body = f"ok mtime={int(png.stat().st_mtime) if png.exists() else 0}\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404, "Not Found")


MAX_LOG_BYTES = 64 * 1024
# Latest status the tablet reported in its log upload ("battery=NN% Status ...")
TABLET: dict = {}


def _remember_tablet(line: str) -> None:
    import json
    import re
    import time

    m = re.match(r"battery=(\d+)% (\w+)", line)
    if not m:
        return
    TABLET.update(battery=int(m.group(1)), status=m.group(2), reported_at=int(time.time()))
    try:  # one-machine setups read this file when rendering; read-only dirs just skip it
        tmp = OUTPUT_DIR / "tablet.json.tmp"
        tmp.write_text(json.dumps(TABLET))
        tmp.replace(OUTPUT_DIR / "tablet.json")
    except OSError:
        pass


def _post(handler: "DashboardHandler") -> None:
    if not handler._authorized():
        handler.send_error(401, "Unauthorized")
        return
    if urllib.parse.urlparse(handler.path).path != "/log":
        handler.send_error(404, "Not Found")
        return
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0 or length > MAX_LOG_BYTES:
        handler.send_error(413, "Log too large")
        return
    text = handler.rfile.read(length).decode("utf-8", "replace")
    # One-way log channel: lines go to this service's journal, nothing else.
    _remember_tablet(text.split("\n", 1)[0])
    for line in text.splitlines():
        clean = "".join(ch for ch in line if ch.isprintable())[:300]
        if clean:
            print(f"rm2| {clean}", flush=True)
    handler.send_response(204)
    handler.end_headers()


DashboardHandler.do_POST = _post  # type: ignore[attr-defined]


def parse_duration(text: str) -> int:
    """'900', '15m', '1h' -> seconds."""
    text = text.strip().lower()
    mult = {"s": 1, "m": 60, "h": 3600}.get(text[-1:], 1)
    num = text[:-1] if text[-1:] in "smh" else text
    seconds = int(float(num) * mult)
    if seconds < 60:
        raise argparse.ArgumentTypeError("render interval must be at least 60 s")
    return seconds


def render_loop(every: int, config: Path, demo: bool) -> None:
    """Render now, then every `every` seconds. Failures are logged and retried."""
    import logging
    import os
    import sys
    import time

    sys.path.insert(0, str(ROOT))
    if demo:
        os.environ["DASHBOARD_DEMO"] = "1"
    import render  # only needed in this mode; the plain server stays stdlib-only

    import tempfile

    log = logging.getLogger("dashboard.serve")
    # Demo data must never land in the real cache (it is the fallback when a source fails)
    cache_dir = Path(tempfile.mkdtemp(prefix="dashboard_demo_cache_")) if demo else (
        Path(os.environ["DASHBOARD_CACHE_DIR"]) if os.environ.get("DASHBOARD_CACHE_DIR") else None)
    while True:
        started = time.monotonic()
        try:
            render.build_dashboard(config, OUTPUT_DIR, cache_dir=cache_dir)
        except Exception:
            log.exception("render failed; keeping the previous image")
        time.sleep(max(30.0, every - (time.monotonic() - started)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the rendered reMarkable dashboard")
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (your LAN IP)")
    parser.add_argument("--port", type=int, default=8119)
    parser.add_argument("--render-every", type=parse_duration, metavar="15m",
                        help="also render on this interval (one-machine setup)")
    parser.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    parser.add_argument("--demo", action="store_true", help="render invented data (with --render-every)")
    args = parser.parse_args()
    if len(TOKEN) < 24:
        raise SystemExit("DASHBOARD_TOKEN is missing or too short; refusing to serve.")
    if args.render_every:
        import threading

        config = ROOT / "demo" / "config.yaml" if args.demo else args.config
        if not config.exists():
            raise SystemExit(f"{config} not found: copy demo/config.yaml to config.yaml and edit it.")
        threading.Thread(target=render_loop, args=(args.render_every, config, args.demo), daemon=True).start()
    import signal
    import sys

    # As PID 1 in a container nothing stops us on SIGTERM unless we handle it
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    srv = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"Serving {OUTPUT_DIR} on http://{args.host}:{args.port} ", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
