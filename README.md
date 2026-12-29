# Network Monitor

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Standard library only](https://img.shields.io/badge/dependencies-stdlib%20only-green)
![Tests](https://img.shields.io/badge/tests-unittest%20(offline)-brightgreen)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow)

A small network/host monitoring tool built as a **personal lab project** to
practise the fundamentals behind network operations work: reachability
checks, latency measurement, uptime tracking, and status dashboards.

> **Honest labelling:** this is a personal/lab project built for learning and
> portfolio purposes. It has not been deployed in a production environment,
> and it is not a replacement for production monitoring platforms (e.g.
> Zabbix, PRTG, Nagios).

**Author:** Yash Patel — Computer Systems Technician – Networking diploma
(St. Clair College, 2025) + CCNA (2025), targeting entry-level network
technician / NOC Tier 1 roles.
**Contact:** yashh.patell03@gmail.com ·
**GitHub:** https://github.com/yash-patel-it

## Features

- **Four check types**, all Python standard library only (no pip installs):
  - **TCP** — connect to `host:port`, measure connect latency
  - **DNS** — resolve a hostname, report the addresses returned
  - **HTTP/HTTPS** — fetch a URL, report status code + latency
    (2xx/3xx = up, 4xx/5xx and connection errors = down)
  - **ICMP** — one ping via the system `ping` binary, with graceful
    fallback (a clear "ping unavailable" result, not a crash) when `ping`
    is missing or not permitted
- **JSON target config** with validation (types, ports, URLs, intervals,
  duplicate names) and clear error messages
- **SQLite history** — every check is recorded; uptime % and
  last-status/latency are computed from that history
- **Events log** — `up->down` and `down->up` transitions are recorded once,
  when the state actually changes
- **CLI modes**:
  - `check` — one check cycle, table output, exit code `0` (all up) / `1`
    (something down) / `2` (config error), so it can be scripted or cron'd
  - `serve` — web dashboard with per-target cards (status, latency, uptime,
    last check), recent events, and auto-refresh; self-contained inline
    CSS/JS, no CDN or external assets; also exposes `/api/status` (JSON)
    and `/healthz`
  - `history` (alias `report`) — recent checks, transitions, and an uptime
    summary table from the SQLite history

## Quickstart

Requires Python 3.10+. No dependencies to install.

```bash
cd network-monitor

# One check cycle against the demo targets (localhost + example.com)
python3 -m network_monitor check --config targets.example.json

# Web dashboard at http://127.0.0.1:8000/ (keeps checking on each
# target's interval; Ctrl+C to stop)
python3 -m network_monitor serve --config targets.example.json --port 8000

# History / uptime report from the recorded checks
python3 -m network_monitor history --config targets.example.json

# Help for any mode
python3 -m network_monitor --help
python3 -m network_monitor check --help
```

History is stored in `monitor.db` by default (override with `--db`).
The database file is git-ignored — it is runtime data, not source.

### Example `check` output

```
TARGET                      TYPE  ADDRESS          STATUS  LATENCY  UPTIME
--------------------------  ----  ---------------  ------  -------  -------
Loopback ping               ICMP  127.0.0.1        UP      0.1 ms   100.00%
Localhost DNS               DNS   localhost        UP      0.3 ms   100.00%
Example.com DNS             DNS   example.com      UP      4.2 ms   100.00%
Example.com HTTPS (TCP 443) TCP   example.com:443  UP      18.0 ms  100.00%
Example.com HTTP            HTTP  https://example.com/  UP  42.0 ms  100.00%

5/5 targets up.
```

(Numbers are illustrative — yours will vary with your network.)

## Configuration

Targets live in a JSON file (see `targets.example.json`). Copy it to
`targets.json` for your own hosts — that filename is git-ignored so personal
targets stay local.

```json
{
  "targets": [
    {"name": "Loopback ping", "type": "icmp", "host": "127.0.0.1",
     "interval": 30, "timeout": 3},
    {"name": "Localhost DNS", "type": "dns", "host": "localhost",
     "interval": 60, "timeout": 5},
    {"name": "Example.com HTTPS (TCP 443)", "type": "tcp",
     "host": "example.com", "port": 443, "interval": 60, "timeout": 5},
    {"name": "Example.com HTTP", "type": "http",
     "url": "https://example.com/", "interval": 60, "timeout": 5}
  ]
}
```

| Field      | Required for     | Meaning                                             |
|------------|------------------|-----------------------------------------------------|
| `name`     | all              | Unique display name                                 |
| `type`     | all              | `tcp`, `dns`, `http`, or `icmp`                     |
| `host`     | tcp, dns, icmp   | Hostname or IP address                              |
| `port`     | tcp              | TCP port, 1–65535                                   |
| `url`      | http             | Full `http://` or `https://` URL                    |
| `interval` | optional (60)    | Seconds between checks in `serve` mode              |
| `timeout`  | optional (5)     | Per-check timeout in seconds                        |

## Architecture

```
targets.json ──► config.py ──► checkers.py ──► storage.py ──► cli.py (check/history)
  (JSON)        validate      tcp/dns/       SQLite: checks    dashboard.py (serve)
                               http/icmp     + events, uptime   cards + events + JSON API
```

| Module | Responsibility |
|--------|----------------|
| `network_monitor/config.py` | Load/validate the JSON target config into `Target` objects |
| `network_monitor/checkers.py` | One checker per type; each returns status, latency, message |
| `network_monitor/storage.py` | SQLite history, uptime %, transition/event detection |
| `network_monitor/dashboard.py` | `http.server` dashboard (inline CSS/JS), background checker thread, `/api/status` |
| `network_monitor/cli.py` | `argparse` CLI: `check`, `serve`, `history`/`report` |

Data flow: a check cycle runs each target's checker, stores the result in
SQLite, and logs an event only if the status changed since the previous
check. Uptime and last-status are always derived from stored history, so
the CLI table, the history report, and the dashboard all agree.

## Tests

Offline `unittest` suite — mocks and local sockets only, no internet needed:

```bash
python3 -m unittest discover -s tests -v
```

Coverage includes config parsing/validation, TCP/DNS/HTTP/ICMP checker logic
(including the missing-`ping` fallback and HTTP 500 handling), uptime
calculation, up/down transition detection, and dashboard rendering/escaping.

## Skills demonstrated

- TCP/IP fundamentals in practice: TCP connect checks, DNS resolution,
  HTTP status semantics, ICMP echo via the system `ping`
- Python (stdlib only): `socket`, `urllib`, `subprocess`, `sqlite3`,
  `http.server`, `argparse`, `threading`, dataclasses, type hints
- Data modelling: check history vs. transition events, uptime derived
  from recorded samples
- Defensive design: config validation, timeouts, graceful degradation when
  `ping` is unavailable, HTML escaping in the dashboard
- Testing without a network: mocks, ephemeral local servers/sockets,
  temporary databases
- CLI design: scriptable exit codes, `--help`, table output

## What I learned

- A "down" result needs a reason, not just a colour — storing the error
  message with every check makes the history actually useful for
  troubleshooting (refused vs. timeout vs. DNS failure are very different
  problems).
- Transition events are more valuable than raw samples for alerting:
  logging only `up->down` / `down->up` changes keeps the events view
  readable even with frequent checks.
- Some checks have platform quirks: `ping` flags and timeout units differ
  between Linux/macOS/Windows, and ICMP may be unavailable entirely in
  restricted environments — the checker has to degrade gracefully instead
  of crashing the whole monitor.
- `socket.getaddrinfo` has no timeout parameter, so DNS check latency is
  bounded by the OS resolver, not my config — worth knowing before trusting
  a "timeout" setting.
- Deriving uptime/last-status from one stored history (instead of keeping
  separate in-memory state) means the CLI, report, and dashboard can never
  disagree with each other.

## Limitations

- Single-process, single-host lab tool: no distributed probes, no alerting
  (email/SMS/webhooks), no authentication on the dashboard — bind it to
  localhost (the default) unless you put it behind something trusted.
- Checks run sequentially per cycle in `check` mode; in `serve` mode a
  single background thread checks targets as they come due.
- ICMP depends on the system `ping` binary and its permissions.
- Uptime % is a simple share of recorded checks, not time-weighted.

## Roadmap

- [ ] Alerting on transitions (webhook / email) with flap damping
- [ ] Latency history chart on the dashboard (inline SVG, still no CDN)
- [ ] Time-windowed uptime (last 24h / 7d) and time-weighted calculation
- [ ] Concurrent checks with a small thread pool for larger target lists
- [ ] Optional TLS certificate expiry check for HTTPS targets
- [ ] Export history to CSV

## License

MIT — see [LICENSE](LICENSE). © 2026 Yash Patel.

## Live demo (Vercel)

Deployed as a Python serverless function: `api/index.py` exposes a WSGI
app (`network_monitor/wsgi.py`) and `vercel.json` rewrites all paths to
it. No dependencies. Serverless has no background scheduler, so checks
run on request (concurrently, short timeouts, 30-second in-memory cache)
against public demo targets only: example.com DNS + HTTPS, Cloudflare
DNS (1.1.1.1 TCP 53), Google HTTPS (TCP 443). No ICMP.

**Demo limitation:** history is an ephemeral `/tmp` SQLite file — uptime
and events cover the current instance's lifetime and reset on cold
start. `/api/status` says so too (`"demo": true`).
