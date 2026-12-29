"""Target configuration loading and validation.

Config is JSON, either a list of targets or an object with a ``targets`` list::

    {
      "targets": [
        {"name": "Localhost DNS", "type": "dns", "host": "localhost",
         "interval": 60, "timeout": 5},
        {"name": "Example HTTPS", "type": "tcp", "host": "example.com",
         "port": 443, "interval": 60, "timeout": 5},
        {"name": "Example HTTP", "type": "http", "url": "https://example.com/",
         "interval": 60, "timeout": 5},
        {"name": "Loopback ping", "type": "icmp", "host": "127.0.0.1",
         "interval": 60, "timeout": 5}
      ]
    }
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

VALID_TYPES = ("tcp", "dns", "http", "icmp")


class ConfigError(ValueError):
    """Raised when a target configuration is invalid."""


@dataclass(frozen=True)
class Target:
    """One monitored target."""

    name: str
    type: str  # tcp | dns | http | icmp
    host: str = ""
    port: int | None = None
    url: str | None = None
    interval: float = 60.0
    timeout: float = 5.0

    @property
    def display_address(self) -> str:
        """Human-readable address for tables and the dashboard."""
        if self.type == "http":
            return self.url or self.host
        if self.type == "tcp":
            return f"{self.host}:{self.port}"
        return self.host


def _require_number(value: Any, field: str, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"target {name!r}: {field} must be a number")
    if value <= 0:
        raise ConfigError(f"target {name!r}: {field} must be > 0")
    return float(value)


def parse_target(raw: Any, index: int = 0) -> Target:
    """Validate one raw target mapping and return a :class:`Target`."""
    if not isinstance(raw, dict):
        raise ConfigError(f"target #{index}: must be a JSON object")

    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(f"target #{index}: 'name' must be a non-empty string")
    name = name.strip()

    ttype = raw.get("type")
    if ttype not in VALID_TYPES:
        raise ConfigError(
            f"target {name!r}: 'type' must be one of {', '.join(VALID_TYPES)}"
        )

    host = raw.get("host", "")
    if host is None:
        host = ""
    if not isinstance(host, str):
        raise ConfigError(f"target {name!r}: 'host' must be a string")
    host = host.strip()

    port = raw.get("port")
    url = raw.get("url")
    if url is not None and not isinstance(url, str):
        raise ConfigError(f"target {name!r}: 'url' must be a string")

    if ttype in ("tcp", "dns", "icmp") and not host:
        raise ConfigError(f"target {name!r}: 'host' is required for {ttype} targets")

    if ttype == "tcp":
        if isinstance(port, bool) or not isinstance(port, int):
            raise ConfigError(f"target {name!r}: 'port' (integer) is required for tcp targets")
        if not 1 <= port <= 65535:
            raise ConfigError(f"target {name!r}: 'port' must be between 1 and 65535")
    elif port is not None:
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ConfigError(f"target {name!r}: 'port' must be between 1 and 65535")

    if ttype == "http":
        if not url:
            raise ConfigError(f"target {name!r}: 'url' is required for http targets")
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ConfigError(f"target {name!r}: 'url' must be a valid http(s) URL")
        if not host:
            host = parsed.hostname or ""

    interval = _require_number(raw.get("interval", 60), "interval", name)
    timeout = _require_number(raw.get("timeout", 5), "timeout", name)

    return Target(
        name=name,
        type=ttype,
        host=host,
        port=port,
        url=url,
        interval=interval,
        timeout=timeout,
    )


def parse_config(data: Any) -> list[Target]:
    """Validate already-decoded JSON data and return the target list."""
    if isinstance(data, dict):
        raw_targets = data.get("targets")
        if raw_targets is None:
            raise ConfigError("config object must contain a 'targets' list")
    elif isinstance(data, list):
        raw_targets = data
    else:
        raise ConfigError("config must be a JSON list or an object with 'targets'")

    if not isinstance(raw_targets, list) or not raw_targets:
        raise ConfigError("'targets' must be a non-empty list")

    targets = [parse_target(raw, i) for i, raw in enumerate(raw_targets)]

    seen: set[str] = set()
    for target in targets:
        if target.name in seen:
            raise ConfigError(f"duplicate target name: {target.name!r}")
        seen.add(target.name)
    return targets


def load_config(path: str | Path) -> list[Target]:
    """Load and validate targets from a JSON file."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"invalid JSON in {path}: {exc}") from exc
    return parse_config(data)
