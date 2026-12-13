"""The LAN server: token required, interval and log endpoints, fail-closed start."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "test-token-test-token-test-token"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Serve(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        out = Path(cls.dir.name)
        (out / "dashboard.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
        (out / "interval.txt").write_text("1800\n")
        cls.port = free_port()
        env = {**os.environ, "DASHBOARD_TOKEN": TOKEN, "DASHBOARD_OUTPUT_DIR": str(out)}
        cls.proc = subprocess.Popen([sys.executable, str(ROOT / "serve.py"), "--port", str(cls.port)],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", cls.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.log = cls.proc.communicate(timeout=5)[0]
        cls.dir.cleanup()

    def req(self, path, data=None, auth=True):
        headers = {"Authorization": f"Bearer {TOKEN}"} if auth else {}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers)
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def test_png_needs_token(self):
        self.assertEqual(self.req("/dashboard.png", auth=False)[0], 401)
        status, body = self.req("/dashboard.png")
        self.assertEqual((status, body[:4]), (200, b"\x89PNG"))

    def test_interval(self):
        self.assertEqual(self.req("/interval"), (200, b"1800\n"))

    def test_log_accepts_lines(self):
        self.assertEqual(self.req("/log", data=b"hello\nworld")[0], 204)
        self.assertEqual(self.req("/log", data=b"x", auth=False)[0], 401)

    def test_tablet_status_from_log_upload(self):
        import json

        self.assertEqual(self.req("/log", data=b"battery=17% Discharging uptime=12.0s\nmore")[0], 204)
        status, body = self.req("/tablet")
        self.assertEqual(status, 200)
        self.assertEqual({k: v for k, v in json.loads(body).items() if k != "reported_at"},
                         {"battery": 17, "status": "Discharging"})
        self.assertEqual(self.req("/tablet", auth=False)[0], 401)

    def test_refuses_to_start_without_token(self):
        env = {k: v for k, v in os.environ.items() if k != "DASHBOARD_TOKEN"}
        p = subprocess.run([sys.executable, str(ROOT / "serve.py"), "--port", str(free_port())],
                           env=env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
