"""Checker tests: mocks + local sockets only — no internet required."""

import socket
import subprocess
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from network_monitor import checkers
from network_monitor.config import Target


def target(ttype, **kwargs):
    defaults = {"name": "t", "type": ttype, "host": "127.0.0.1", "timeout": 2}
    defaults.update(kwargs)
    return Target(**defaults)


class TestTcp(unittest.TestCase):
    def test_tcp_up_against_local_listener(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        try:
            result = checkers.check_tcp(target("tcp", port=port))
        finally:
            listener.close()
        self.assertEqual(result.status, "up")
        self.assertIsNotNone(result.latency_ms)

    def test_tcp_down_on_refused(self):
        with mock.patch.object(checkers.socket, "create_connection",
                               side_effect=ConnectionRefusedError("refused")):
            result = checkers.check_tcp(target("tcp", port=9))
        self.assertEqual(result.status, "down")
        self.assertIn("refused", result.message)


class TestDns(unittest.TestCase):
    def test_dns_up_mocked(self):
        fake = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
        with mock.patch.object(checkers.socket, "getaddrinfo", return_value=fake):
            result = checkers.check_dns(target("dns", host="localhost"))
        self.assertEqual(result.status, "up")
        self.assertIn("127.0.0.1", result.message)

    def test_dns_down_mocked(self):
        with mock.patch.object(checkers.socket, "getaddrinfo",
                               side_effect=socket.gaierror("no such host")):
            result = checkers.check_dns(target("dns", host="nope.invalid"))
        self.assertEqual(result.status, "down")


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        code = 500 if self.path == "/fail" else 200
        self.send_response(code)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


class TestHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_http_up_local_server(self):
        result = checkers.check_http(
            target("http", url=f"http://127.0.0.1:{self.port}/"))
        self.assertEqual(result.status, "up")
        self.assertIn("200", result.message)
        self.assertIsNotNone(result.latency_ms)

    def test_http_500_is_down(self):
        result = checkers.check_http(
            target("http", url=f"http://127.0.0.1:{self.port}/fail"))
        self.assertEqual(result.status, "down")
        self.assertIn("500", result.message)

    def test_http_connection_error_is_down(self):
        with mock.patch.object(checkers.urllib.request, "urlopen",
                               side_effect=urllib.error.URLError("boom")):
            result = checkers.check_http(target("http", url="http://127.0.0.1:9/"))
        self.assertEqual(result.status, "down")


class TestIcmp(unittest.TestCase):
    def test_icmp_up_parses_latency(self):
        completed = subprocess.CompletedProcess(
            args=["ping"], returncode=0,
            stdout="64 bytes from 127.0.0.1: icmp_seq=1 time=0.42 ms", stderr="")
        with mock.patch.object(checkers.subprocess, "run", return_value=completed):
            result = checkers.check_icmp(target("icmp"))
        self.assertEqual(result.status, "up")
        self.assertAlmostEqual(result.latency_ms, 0.42)

    def test_icmp_down_nonzero_exit(self):
        completed = subprocess.CompletedProcess(
            args=["ping"], returncode=1, stdout="", stderr="Destination unreachable")
        with mock.patch.object(checkers.subprocess, "run", return_value=completed):
            result = checkers.check_icmp(target("icmp"))
        self.assertEqual(result.status, "down")

    def test_icmp_graceful_fallback_when_ping_missing(self):
        with mock.patch.object(checkers.subprocess, "run",
                               side_effect=FileNotFoundError("ping")):
            result = checkers.check_icmp(target("icmp"))
        self.assertEqual(result.status, "down")
        self.assertIn("ping", result.message)
        self.assertIn("not found", result.message)


class TestDispatch(unittest.TestCase):
    def test_check_target_dispatches_by_type(self):
        fake = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
        with mock.patch.object(checkers.socket, "getaddrinfo", return_value=fake):
            result = checkers.check_target(target("dns", host="localhost"))
        self.assertEqual(result.status, "up")


if __name__ == "__main__":
    unittest.main()
