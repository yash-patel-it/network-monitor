"""Command-line interface: ``check``, ``serve``, and ``history`` modes."""

from __future__ import annotations

import argparse
import sys

from .checkers import CheckResult, check_target
from .config import ConfigError, Target, load_config
from .dashboard import serve
from .storage import Store, format_timestamp

DEFAULT_CONFIG = "targets.example.json"
DEFAULT_DB = "monitor.db"


def format_table(rows: list[dict]) -> str:
    """Render summary rows as a plain-text table."""
    headers = ["TARGET", "TYPE", "ADDRESS", "STATUS", "LATENCY", "UPTIME"]
    body = []
    for r in rows:
        latency = f"{r['latency_ms']:.1f} ms" if r["latency_ms"] is not None else "-"
        uptime = f"{r['uptime_percent']:.2f}%" if r["uptime_percent"] is not None else "-"
        body.append([str(r["name"]), str(r["type"]).upper(), str(r["address"]),
                     str(r["status"]).upper(), latency, uptime])
    widths = [max(len(headers[i]), *(len(row[i]) for row in body)) if body else len(headers[i])
              for i in range(len(headers))]

    def line(cells: list[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    return "\n".join([line(headers), line(["-" * w for w in widths]),
                      *(line(row) for row in body)])


def run_check_cycle(targets: list[Target], store: Store) -> list[CheckResult]:
    """Check every target once, record results, and return them."""
    results = []
    for target in targets:
        result = check_target(target)
        transition = store.record(result)
        if transition:
            print(f"Event: {target.name} {transition} — {result.message}")
        results.append(result)
    return results


def cmd_check(args: argparse.Namespace) -> int:
    targets = load_config(args.config)
    with Store(args.db) as store:
        results = run_check_cycle(targets, store)
        print(format_table(store.summary(targets)))
        for result in results:
            print(f"  {result.target_name}: {result.message}")
    down = [r for r in results if not r.is_up]
    print(f"\n{len(results) - len(down)}/{len(results)} targets up.")
    return 1 if down else 0


def cmd_serve(args: argparse.Namespace) -> int:
    targets = load_config(args.config)
    store = Store(args.db)
    try:
        serve(targets, store, host=args.host, port=args.port,
              run_checks=not args.no_check)
    finally:
        store.close()
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    with Store(args.db) as store:
        if args.config:
            print(format_table(store.summary(load_config(args.config))))
            print()
        print("Recent checks:")
        for row in store.history(args.target, args.limit):
            latency = f"{row['latency_ms']:.1f} ms" if row["latency_ms"] is not None else "-"
            print(f"  {format_timestamp(row['checked_at'])}  {row['target_name']}"
                  f"  {row['status'].upper():4}  {latency:>10}  {row['message']}")
        print("\nRecent events (up/down transitions):")
        events = store.recent_events(args.limit)
        if not events:
            print("  (none recorded)")
        for event in events:
            print(f"  {format_timestamp(event['created_at'])}  {event['target_name']}"
                  f"  {event['event_type']}  {event['message']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="network-monitor",
        description="Monitor TCP/DNS/HTTP/ICMP targets, record history in "
                    "SQLite, and serve a small web dashboard. "
                    "Personal/lab project; Python standard library only.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="run one check cycle and print a table "
                                           "(exit 1 if any target is down)")
    p_check.add_argument("--config", default=DEFAULT_CONFIG,
                         help=f"targets JSON file (default: {DEFAULT_CONFIG})")
    p_check.add_argument("--db", default=DEFAULT_DB,
                         help=f"SQLite history file (default: {DEFAULT_DB})")
    p_check.set_defaults(func=cmd_check)

    p_serve = sub.add_parser("serve", help="serve the web dashboard and keep checking")
    p_serve.add_argument("--config", default=DEFAULT_CONFIG,
                         help=f"targets JSON file (default: {DEFAULT_CONFIG})")
    p_serve.add_argument("--db", default=DEFAULT_DB,
                         help=f"SQLite history file (default: {DEFAULT_DB})")
    p_serve.add_argument("--host", default="127.0.0.1",
                         help="bind address (default: 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8000,
                         help="bind port (default: 8000)")
    p_serve.add_argument("--no-check", action="store_true",
                         help="serve existing history only, without running checks")
    p_serve.set_defaults(func=cmd_serve)

    p_hist = sub.add_parser("history", aliases=["report"],
                            help="print recent checks, transitions, and uptime summary")
    p_hist.add_argument("--config", default=None,
                        help="optional targets JSON file for the uptime summary table")
    p_hist.add_argument("--db", default=DEFAULT_DB,
                        help=f"SQLite history file (default: {DEFAULT_DB})")
    p_hist.add_argument("--target", default=None, help="only show this target name")
    p_hist.add_argument("--limit", type=int, default=20,
                        help="max rows to show (default: 20)")
    p_hist.set_defaults(func=cmd_history)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
