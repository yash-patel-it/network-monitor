"""SQLite history, uptime calculation, and up/down transition events."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .checkers import CheckResult
from .config import Target

_SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_name TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('up', 'down')),
    latency_ms  REAL,
    message     TEXT NOT NULL,
    checked_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_checks_target_time
    ON checks (target_name, checked_at DESC);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_name TEXT NOT NULL,
    event_type  TEXT NOT NULL,   -- 'up->down' | 'down->up'
    message     TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events (created_at DESC);
"""


def uptime_percent(statuses: list[str]) -> float | None:
    """Percentage of ``up`` entries, or ``None`` when there is no history."""
    if not statuses:
        return None
    up = sum(1 for s in statuses if s == "up")
    return round(100.0 * up / len(statuses), 2)


def detect_transition(previous: str | None, current: str) -> str | None:
    """Return ``'up->down'`` / ``'down->up'`` on a change, else ``None``.

    The first-ever check (``previous is None``) is not a transition.
    """
    if previous is None or previous == current:
        return None
    return f"{previous}->{current}"


class Store:
    """Thin SQLite wrapper for check history and transition events."""

    def __init__(self, db_path: str | Path = "monitor.db") -> None:
        self.db_path = str(db_path)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- writes ---------------------------------------------------------
    def record(self, result: CheckResult) -> str | None:
        """Store a result; log an event on transition. Returns the event type."""
        previous = self.last_status(result.target_name)
        transition = detect_transition(previous, result.status)
        self._conn.execute(
            "INSERT INTO checks (target_name, status, latency_ms, message, checked_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (result.target_name, result.status, result.latency_ms,
             result.message, result.checked_at),
        )
        if transition:
            self._conn.execute(
                "INSERT INTO events (target_name, event_type, message, created_at)"
                " VALUES (?, ?, ?, ?)",
                (result.target_name, transition, result.message, result.checked_at),
            )
        self._conn.commit()
        return transition

    # -- reads ----------------------------------------------------------
    def last_status(self, target_name: str) -> str | None:
        row = self._conn.execute(
            "SELECT status FROM checks WHERE target_name = ?"
            " ORDER BY checked_at DESC, id DESC LIMIT 1",
            (target_name,),
        ).fetchone()
        return row["status"] if row else None

    def last_check(self, target_name: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM checks WHERE target_name = ?"
            " ORDER BY checked_at DESC, id DESC LIMIT 1",
            (target_name,),
        ).fetchone()
        return dict(row) if row else None

    def uptime(self, target_name: str, since: float | None = None) -> float | None:
        """Uptime % from recorded history (optionally since an epoch time)."""
        if since is None:
            rows = self._conn.execute(
                "SELECT status FROM checks WHERE target_name = ?", (target_name,)
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT status FROM checks WHERE target_name = ? AND checked_at >= ?",
                (target_name, since),
            ).fetchall()
        return uptime_percent([r["status"] for r in rows])

    def check_count(self, target_name: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM checks WHERE target_name = ?", (target_name,)
        ).fetchone()
        return int(row["n"])

    def history(self, target_name: str | None = None, limit: int = 20) -> list[dict]:
        if target_name:
            rows = self._conn.execute(
                "SELECT * FROM checks WHERE target_name = ?"
                " ORDER BY checked_at DESC, id DESC LIMIT ?",
                (target_name, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM checks ORDER BY checked_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def recent_events(self, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM events ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def summary(self, targets: list[Target]) -> list[dict]:
        """Per-target last status/latency/uptime for CLI and dashboard."""
        out: list[dict] = []
        for target in targets:
            last = self.last_check(target.name)
            out.append({
                "name": target.name,
                "type": target.type,
                "address": target.display_address,
                "interval": target.interval,
                "status": last["status"] if last else "unknown",
                "latency_ms": last["latency_ms"] if last else None,
                "message": last["message"] if last else "No checks recorded yet",
                "checked_at": last["checked_at"] if last else None,
                "uptime_percent": self.uptime(target.name),
                "checks": self.check_count(target.name),
            })
        return out


def format_timestamp(epoch: float | None) -> str:
    """Format an epoch time for display, or ``-`` when missing."""
    if epoch is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))
