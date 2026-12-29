"""Smoke tests for the Vercel WSGI adapter (offline targets)."""

import io
import json
import os
import tempfile
import unittest

from network_monitor.config import Target
from network_monitor.wsgi import make_wsgi_app


def call(app, path):
    status = {}

    def start_response(s, headers):
        status["s"] = s

    environ = {"REQUEST_METHOD": "GET", "PATH_INFO": path,
               "QUERY_STRING": "", "CONTENT_LENGTH": "0",
               "wsgi.input": io.BytesIO(b"")}
    payload = b"".join(app(environ, start_response))
    return status["s"], payload


class TestWsgi(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.unlink(self.db)
        # Unroutable-ish target with tiny timeout: check runs, records down.
        targets = [Target(name="Localhost DNS", type="dns",
                          host="localhost", interval=60, timeout=2)]
        self.app = make_wsgi_app(self.db, targets=targets)

    def tearDown(self):
        if os.path.exists(self.db):
            os.unlink(self.db)

    def test_healthz(self):
        status, body = call(self.app, "/healthz")
        self.assertTrue(status.startswith("200"))
        self.assertEqual(body, b"ok\n")

    def test_dashboard_and_api(self):
        status, body = call(self.app, "/")
        self.assertTrue(status.startswith("200"))
        self.assertIn(b"Network Monitor", body)
        status, body = call(self.app, "/api/status")
        self.assertTrue(status.startswith("200"))
        data = json.loads(body)
        self.assertEqual(len(data["targets"]), 1)
        self.assertTrue(data["demo"])

    def test_404(self):
        self.assertTrue(call(self.app, "/nope")[0].startswith("404"))


if __name__ == "__main__":
    unittest.main()
