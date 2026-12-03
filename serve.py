#!/usr/bin/env python3
"""Tiny loopback HTTP server to serve the latest rendered dashboard.png / preview.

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
    for line in text.splitlines():
        clean = "".join(ch for ch in line if ch.isprintable())[:300]
        if clean:
            print(f"rm2| {clean}", flush=True)
    handler.send_response(204)
    handler.end_headers()


DashboardHandler.do_POST = _post  # type: ignore[attr-defined]


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve rendered reMarkable dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8119)
    args = parser.parse_args()
    if len(TOKEN) < 24:
        raise SystemExit("DASHBOARD_TOKEN is missing or too short; refusing to serve.")
    srv = ThreadingHTTPServer((args.host, args.port), DashboardHandler)
    print(f"Serving {OUTPUT_DIR} on http://{args.host}:{args.port} ", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
