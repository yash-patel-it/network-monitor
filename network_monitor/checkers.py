"""Checkers for TCP, DNS, HTTP, and ICMP targets (stdlib only)."""

from __future__ import annotations

import platform
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from .config import Target


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single check."""

    target_name: str
    status: str  # "up" | "down"
    latency_ms: float | None
    message: str
    checked_at: float  # epoch seconds

    @property
    def is_up(self) -> bool:
        return self.status == "up"


def _result(target: Target, up: bool, started: float, message: str,
            latency_ms: float | None = None) -> CheckResult:
    if latency_ms is None and up:
        latency_ms = (time.perf_counter() - started) * 1000.0
    return CheckResult(
        target_name=target.name,
        status="up" if up else "down",
        latency_ms=round(latency_ms, 2) if latency_ms is not None else None,
        message=message,
        checked_at=time.time(),
    )


def check_tcp(target: Target) -> CheckResult:
    """Open a TCP connection and measure connect latency."""
    started = time.perf_counter()
    try:
        with socket.create_connection((target.host, target.port), timeout=target.timeout):
            pass
    except OSError as exc:
        return _result(target, False, started, f"TCP connect failed: {exc}")
    return _result(target, True, started, f"TCP connect to {target.host}:{target.port} succeeded")


def check_dns(target: Target) -> CheckResult:
    """Resolve a hostname via the system resolver and measure latency."""
    started = time.perf_counter()
    # getaddrinfo has no timeout parameter; the OS resolver timeout applies.
    # The configured timeout is kept for config consistency / future use.
    try:
        infos = socket.getaddrinfo(target.host, None)
    except OSError as exc:
        return _result(target, False, started, f"DNS resolution failed: {exc}")
    if not infos:
        return _result(target, False, started, "DNS resolution returned no addresses")
    addresses = sorted({info[4][0] for info in infos})
    return _result(target, True, started, f"Resolved to {', '.join(addresses)}")


def check_http(target: Target) -> CheckResult:
    """Fetch a URL; 2xx/3xx is up, other statuses and errors are down."""
    started = time.perf_counter()
    request = urllib.request.Request(
        target.url or "", headers={"User-Agent": "network-monitor/1.0 (lab project)"}
    )
    try:
        with urllib.request.urlopen(request, timeout=target.timeout) as response:
            status = response.getcode()
            response.read(512)  # confirm the body starts arriving; don't download it all
    except urllib.error.HTTPError as exc:
        # Server answered, but with an error status.
        return _result(target, False, started, f"HTTP {exc.code} {exc.reason}")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return _result(target, False, started, f"HTTP request failed: {exc}")
    if 200 <= status < 400:
        return _result(target, True, started, f"HTTP {status}")
    return _result(target, False, started, f"HTTP {status}")


_PING_TIME_RE = re.compile(r"time[=<]\s*([\d.]+)\s*ms", re.IGNORECASE)


def _ping_command(target: Target) -> list[str]:
    if platform.system().lower() == "windows":
        return ["ping", "-n", "1", "-w", str(int(target.timeout * 1000)), target.host]
    # Linux/macOS: -c count, -W timeout (seconds on Linux, ms on macOS --
    # use whole seconds, which is acceptable for a lab tool).
    return ["ping", "-c", "1", "-W", str(max(1, int(target.timeout))), target.host]


def check_icmp(target: Target) -> CheckResult:
    """Ping once via the system ``ping`` binary.

    If ``ping`` is unavailable (not installed, or not permitted), this
    degrades gracefully to a ``down`` result explaining why, instead of
    raising — the monitor keeps running for the other targets.
    """
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            _ping_command(target),
            capture_output=True,
            text=True,
            timeout=target.timeout + 2,
            check=False,
        )
    except FileNotFoundError:
        return _result(target, False, started,
                       "ICMP unavailable: 'ping' executable not found on this system")
    except subprocess.TimeoutExpired:
        return _result(target, False, started, "ICMP ping timed out")
    except OSError as exc:  # e.g. permission errors launching ping
        return _result(target, False, started, f"ICMP unavailable: {exc}")

    output = f"{completed.stdout}\n{completed.stderr}"
    if completed.returncode == 0:
        match = _PING_TIME_RE.search(output)
        latency = float(match.group(1)) if match else None
        return _result(target, True, started, f"Ping reply from {target.host}",
                       latency_ms=latency)
    detail = output.strip().splitlines()[-1] if output.strip() else f"exit code {completed.returncode}"
    return _result(target, False, started, f"Ping failed: {detail}")


_CHECKERS = {
    "tcp": check_tcp,
    "dns": check_dns,
    "http": check_http,
    "icmp": check_icmp,
}


def check_target(target: Target) -> CheckResult:
    """Run the checker matching ``target.type``."""
    return _CHECKERS[target.type](target)
