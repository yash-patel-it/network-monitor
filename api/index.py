"""Vercel serverless entry point (WSGI ``app``).

Checks run on request against public demo targets; history is an
ephemeral /tmp SQLite file and resets on cold start.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from network_monitor.wsgi import make_wsgi_app  # noqa: E402

app = make_wsgi_app(os.environ.get("MONITOR_DB", "/tmp/monitor.db"))
