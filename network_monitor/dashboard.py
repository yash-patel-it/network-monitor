"""Self-contained web dashboard (stdlib http.server, inline CSS/JS, no CDN)."""

from __future__ import annotations

import html
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .checkers import check_target
from .config import Target
from .storage import Store, format_timestamp

_CSS = """
:root{color-scheme:light dark}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;
 background:#0f172a;color:#e2e8f0}
header{padding:1.25rem 1.5rem;border-bottom:1px solid #1e293b}
h1{margin:0;font-size:1.4rem} .sub{color:#94a3b8;margin-top:.25rem;font-size:.9rem}
main{padding:1.5rem;max-width:1100px;margin:0 auto}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:1rem}
.card{background:#1e293b;border:1px solid #334155;border-radius:12px;padding:1rem}
.card h2{margin:0 0 .25rem;font-size:1.05rem;word-break:break-word}
.addr{color:#94a3b8;font-size:.85rem;word-break:break-all}
.badge{display:inline-block;padding:.15rem .6rem;border-radius:999px;
 font-size:.8rem;font-weight:700;text-transform:uppercase}
.up{background:#14532d;color:#86efac}.down{background:#7f1d1d;color:#fca5a5}
.unknown{background:#334155;color:#cbd5e1}
.meta{margin-top:.75rem;font-size:.9rem;line-height:1.6;color:#cbd5e1}
.msg{color:#94a3b8;font-size:.82rem;margin-top:.5rem;word-break:break-word}
section{margin-top:2rem} table{width:100%;border-collapse:collapse;font-size:.9rem}
th,td{text-align:left;padding:.5rem;border-bottom:1px solid #1e293b}
footer{color:#64748b;font-size:.8rem;padding:1rem 1.5rem}
"""

_JS = """
// Auto-refresh: reload the page every 15 seconds.
setTimeout(function(){ window.location.reload(); }, 15000);
document.getElementById('updated').textContent =
  'Last loaded: ' + new Date().toLocaleTimeString() + ' (auto-refreshes every 15s)';
"""


def _fmt_latency(value: float | None) -> str:
    return f"{value:.1f} ms" if value is not None else "-"


def _fmt_uptime(value: float | None) -> str:
    return f"{value:.2f}%" if value is not None else "no history yet"


def render_dashboard(summary: list[dict], events: list[dict]) -> str:
    """Render the dashboard HTML from a store summary and recent events."""
    cards = []
    for item in summary:
        status = html.escape(str(item["status"]))
        cards.append(f"""
        <article class="card">
          <h2>{html.escape(str(item['name']))}</h2>
          <div class="addr">{html.escape(str(item['type']).upper())} &middot;
            {html.escape(str(item['address']))}</div>
          <p><span class="badge {status}">{status}</span></p>
          <div class="meta">
            Latency: {_fmt_latency(item['latency_ms'])}<br>
            Uptime: {_fmt_uptime(item['uptime_percent'])}
              ({item['checks']} checks)<br>
            Last check: {html.escape(format_timestamp(item['checked_at']))}
          </div>
          <div class="msg">{html.escape(str(item['message']))}</div>
        </article>""")

    if events:
        rows = "".join(
            "<tr>"
            f"<td>{html.escape(format_timestamp(e['created_at']))}</td>"
            f"<td>{html.escape(str(e['target_name']))}</td>"
            f"<td>{html.escape(str(e['event_type']))}</td>"
            f"<td>{html.escape(str(e['message']))}</td>"
            "</tr>"
            for e in events
        )
        events_html = (
            "<table><thead><tr><th>Time</th><th>Target</th>"
            f"<th>Transition</th><th>Detail</th></tr></thead><tbody>{rows}</tbody></table>"
        )
    else:
        events_html = "<p>No up/down transitions recorded yet.</p>"

    up_count = sum(1 for i in summary if i["status"] == "up")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>Network Monitor</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <h1>Network Monitor</h1>
  <div class="sub">{up_count}/{len(summary)} targets up &middot;
    <span id="updated"></span></div>
</header>
<main>
  <div class="grid">{''.join(cards)}</div>
  <section>
    <h2>Recent events</h2>
    {events_html}
  </section>
</main>
<footer>Personal/lab project by Yash Patel &middot; Python standard library only</footer>
<script>{_JS}</script>
</body>
</html>"""


def make_handler(targets: list[Target], store: Store, lock: threading.Lock):
    """Build a request-handler class bound to these targets/store."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "NetworkMonitor/1.0"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass  # keep console output clean

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            if self.path in ("/", "/index.html"):
                with lock:
                    page = render_dashboard(store.summary(targets), store.recent_events(20))
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/api/status":
                with lock:
                    payload = {
                        "targets": store.summary(targets),
                        "events": store.recent_events(20),
                    }
                self._send(200, json.dumps(payload, indent=2).encode("utf-8"),
                           "application/json")
            elif self.path == "/healthz":
                self._send(200, b"ok\n", "text/plain; charset=utf-8")
            else:
                self._send(404, b"not found\n", "text/plain; charset=utf-8")

    return Handler


def _scheduler(targets: list[Target], store: Store, lock: threading.Lock,
               stop: threading.Event) -> None:
    """Check each target when its interval comes due, until stopped."""
    next_due = {t.name: 0.0 for t in targets}  # everything due immediately
    while not stop.is_set():
        now = time.monotonic()
        for target in targets:
            if stop.is_set():
                break
            if now >= next_due[target.name]:
                result = check_target(target)
                with lock:
                    store.record(result)
                next_due[target.name] = time.monotonic() + target.interval
        stop.wait(0.5)


def serve(targets: list[Target], store: Store, host: str = "127.0.0.1",
          port: int = 8000, run_checks: bool = True) -> None:
    """Serve the dashboard (blocking) with a background checker thread."""
    lock = threading.Lock()
    stop = threading.Event()
    worker = None
    if run_checks:
        worker = threading.Thread(
            target=_scheduler, args=(targets, store, lock, stop), daemon=True
        )
        worker.start()
    server = ThreadingHTTPServer((host, port), make_handler(targets, store, lock))
    print(f"Dashboard: http://{host}:{port}/  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        stop.set()
        server.server_close()
        if worker is not None:
            worker.join(timeout=2)
