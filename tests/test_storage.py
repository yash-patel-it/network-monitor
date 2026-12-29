"""Storage, uptime, and transition/event tests (temp SQLite files)."""

import tempfile
import time
import unittest
from pathlib import Path

from network_monitor.checkers import CheckResult
from network_monitor.config import Target
from network_monitor.storage import Store, detect_transition, uptime_percent


def result(name="t", status="up", latency=1.5, at=None):
    return CheckResult(target_name=name, status=status, latency_ms=latency,
                       message=f"{status} msg", checked_at=at or time.time())


class TestUptimeMath(unittest.TestCase):
    def test_uptime_percent(self):
        self.assertIsNone(uptime_percent([]))
        self.assertEqual(uptime_percent(["up", "up"]), 100.0)
        self.assertEqual(uptime_percent(["down"]), 0.0)
        self.assertEqual(uptime_percent(["up", "down", "up", "up"]), 75.0)

    def test_detect_transition(self):
        self.assertIsNone(detect_transition(None, "up"))   # first check
        self.assertIsNone(detect_transition("up", "up"))
        self.assertIsNone(detect_transition("down", "down"))
        self.assertEqual(detect_transition("up", "down"), "up->down")
        self.assertEqual(detect_transition("down", "up"), "down->up")


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "test.db")
        self.now = time.time()

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_record_uptime_and_summary(self):
        target = Target(name="t", type="dns", host="localhost")
        for i, status in enumerate(["up", "up", "down", "up"]):
            self.store.record(result(status=status, at=self.now + i))
        self.assertEqual(self.store.uptime("t"), 75.0)
        self.assertEqual(self.store.last_status("t"), "up")
        summary = self.store.summary([target])[0]
        self.assertEqual(summary["status"], "up")
        self.assertEqual(summary["uptime_percent"], 75.0)
        self.assertEqual(summary["checks"], 4)
        self.assertEqual(summary["latency_ms"], 1.5)

    def test_transition_events_logged_once_per_change(self):
        sequence = ["up", "up", "down", "down", "up"]
        transitions = [
            self.store.record(result(status=s, at=self.now + i))
            for i, s in enumerate(sequence)
        ]
        self.assertEqual(transitions, [None, None, "up->down", None, "down->up"])
        events = self.store.recent_events()
        self.assertEqual([e["event_type"] for e in events],
                         ["down->up", "up->down"])  # newest first

    def test_unknown_target_summary_and_history(self):
        target = Target(name="never-checked", type="icmp", host="127.0.0.1")
        summary = self.store.summary([target])[0]
        self.assertEqual(summary["status"], "unknown")
        self.assertIsNone(summary["uptime_percent"])
        self.assertEqual(self.store.history("never-checked"), [])

    def test_history_filter_and_limit(self):
        for i in range(5):
            self.store.record(result(name="a", at=self.now + i))
            self.store.record(result(name="b", at=self.now + i))
        self.assertEqual(len(self.store.history("a", limit=3)), 3)
        self.assertEqual(len(self.store.history(limit=4)), 4)


if __name__ == "__main__":
    unittest.main()
