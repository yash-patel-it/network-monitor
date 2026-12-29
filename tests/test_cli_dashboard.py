"""CLI table formatting and dashboard rendering tests (offline)."""

import unittest

from network_monitor.cli import build_parser, format_table
from network_monitor.dashboard import render_dashboard


class TestCli(unittest.TestCase):
    def test_parser_has_modes(self):
        parser = build_parser()
        args = parser.parse_args(["check", "--config", "x.json", "--db", "y.db"])
        self.assertEqual(args.command, "check")
        args = parser.parse_args(["serve", "--port", "9000"])
        self.assertEqual(args.port, 9000)
        args = parser.parse_args(["history", "--limit", "5"])
        self.assertEqual(args.limit, 5)

    def test_format_table(self):
        table = format_table([{
            "name": "Loopback", "type": "icmp", "address": "127.0.0.1",
            "status": "up", "latency_ms": 0.4, "uptime_percent": 100.0,
        }])
        self.assertIn("TARGET", table)
        self.assertIn("Loopback", table)
        self.assertIn("UP", table)
        self.assertIn("100.00%", table)


class TestDashboard(unittest.TestCase):
    def test_render_cards_and_events_escaped(self):
        summary = [{
            "name": "<script>alert(1)</script>", "type": "tcp",
            "address": "127.0.0.1:22", "status": "down", "latency_ms": None,
            "uptime_percent": 50.0, "checks": 2, "checked_at": None,
            "message": "refused",
        }]
        events = [{
            "created_at": None, "target_name": "x",
            "event_type": "up->down", "message": "refused",
        }]
        page = render_dashboard(summary, events)
        self.assertIn("Network Monitor", page)
        self.assertIn("up-&gt;down", page)
        self.assertNotIn("<script>alert(1)</script>", page)  # escaped
        self.assertIn("auto-refresh", page.lower())
        # Self-contained: no external assets.
        self.assertNotIn("http://cdn", page)
        self.assertNotIn("https://cdn", page)


if __name__ == "__main__":
    unittest.main()
