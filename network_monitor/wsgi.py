"""WSGI adapter for serverless hosting (Vercel).

Serverless has no background scheduler, so checks run on request
(concurrently, short timeouts) and results are cached in memory for
30 seconds so dashboard auto-refresh does not hammer the targets.
History is kept in an ephemeral /tmp SQLite file: uptime/events cover
the current instance's lifetime and reset on cold start — labelled as
a demo on the page footer via the summary counts.

Public demo targets only (no ICMP — ping is unreliable in serverless):
example.com DNS + HTTPS, Cloudflare DNS TCP 53, Google HTTPS.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus

from .checkers import check_target
from .config import Target
from .dashboard import render_dashboard
from .storage import Store

DEMO_TARGETS = [
    Target(name="Example.com DNS", type="dns", host="example.com",
           interval=60, timeout=3),
    Target(name="Example.com HTTPS", type="http",
           url="https://example.com/", interval=60, timeout=4),
    Target(name="Cloudflare DNS (TCP 53)", type="tcp", host="1.1.1.1",
           port=53, interval=60, timeout=3),
    Target(name="Google HTTPS (TCP 443)", type="tcp", host="www.google.com",
           port=443, interval=60, timeout=4),
]

_CACHE_SECONDS = 30.0


def make_wsgi_app(db_path: str = "/tmp/monitor.db",
                  targets: list[Target] | None = None):
    """Build a WSGI app; checks run on request with a 30s cache."""
    targets = targets or DEMO_TARGETS
    store = Store(db_path)
    lock = threading.Lock()
    state = {"last_run": 0.0}

    def refresh_if_stale() -> None:
        now = time.monotonic()
        if now - state["last_run"] < _CACHE_SECONDS:
            return
        state["last_run"] = now
        with ThreadPoolExecutor(max_workers=len(targets)) as pool:
            results = list(pool.map(check_target, targets))
        for result in results:
            store.record(result)

    def app(environ, start_response):
        path = (environ.get("PATH_INFO") or "/").rstrip("/") or "/"

        def respond(body: bytes, status: int, content_type: str):
            start_response(f"{status} {HTTPStatus(status).phrase}",
                           [("Content-Type", content_type),
                            ("Content-Length", str(len(body)))])
            return [body]

        if environ.get("REQUEST_METHOD", "GET") != "GET":
            return respond(b"method not allowed\n", 405, "text/plain")
        if path == "/healthz":
            return respond(b"ok\n", 200, "text/plain; charset=utf-8")
        if path in ("/", "/index.html", "/api/status"):
            with lock:
                refresh_if_stale()
                summary = store.summary(targets)
                events = store.recent_events(20)
            if path == "/api/status":
                payload = {"targets": summary, "events": events,
                           "demo": True,
                           "note": "Ephemeral serverless demo; history "
                                   "resets on cold start."}
                return respond(json.dumps(payload, indent=2).encode(),
                               200, "application/json")
            return respond(render_dashboard(summary, events).encode(),
                           200, "text/html; charset=utf-8")
        return respond(b"not found\n", 404, "text/plain; charset=utf-8")

    return app
