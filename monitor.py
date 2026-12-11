"""Monitoring loop + command line interface.

Examples:
    python monitor.py add RELIANCE.NS TCS.NS
    python monitor.py rule RELIANCE.NS above 3000
    python monitor.py rule TCS.NS pct_down 2
    python monitor.py run                 # poll forever
    python monitor.py run --once          # single cycle
    python monitor.py run --provider demo # offline demo data
"""
from __future__ import annotations

import argparse
import signal
import sys
import time

from alerts import CONDITIONS, AlertEngine
from api_client import MarketDataError, MarketDataProvider, get_provider
from config import settings
from database import Database
from logger import get_logger

log = get_logger(__name__)


class Monitor:
    def __init__(self, db: Database, provider: MarketDataProvider):
        self.db = db
        self.provider = provider
        self.engine = AlertEngine(db)
        self._stop = False

    def poll_once(self) -> int:
        """Fetch every watchlist symbol once. Returns number of successful fetches."""
        ok = 0
        for symbol in self.db.get_watchlist():
            try:
                quote = self.provider.get_quote(symbol)
            except MarketDataError as exc:
                log.error("Skipping %s: %s", symbol, exc)
                continue
            except Exception:  # never let one symbol kill the loop
                log.exception("Unexpected error for %s", symbol)
                continue
            self.db.save_price(quote.symbol, quote.price, quote.prev_close, quote.timestamp)
            self.engine.check(quote)
            log.info("%s %.2f", quote.symbol, quote.price)
            ok += 1
        return ok

    def run(self, interval: int | None = None) -> None:
        interval = interval or settings.poll_interval_sec
        signal.signal(signal.SIGINT, lambda *_: setattr(self, "_stop", True))
        log.info("Monitoring started (every %ss). Ctrl+C to stop.", interval)
        while not self._stop:
            self.poll_once()
            for _ in range(interval):
                if self._stop:
                    break
                time.sleep(1)
        log.info("Monitoring stopped.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="MarketPulse - stock monitoring & alerts")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="add symbols to the watchlist")
    a.add_argument("symbols", nargs="+")
    r = sub.add_parser("remove", help="remove symbols from the watchlist")
    r.add_argument("symbols", nargs="+")
    sub.add_parser("list", help="show watchlist and rules")

    rule = sub.add_parser("rule", help="create an alert rule")
    rule.add_argument("symbol")
    rule.add_argument("condition", choices=CONDITIONS)
    rule.add_argument("threshold", type=float)

    run = sub.add_parser("run", help="start polling")
    run.add_argument("--once", action="store_true")
    run.add_argument("--interval", type=int)
    run.add_argument("--provider", choices=["yahoo", "demo"])
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    provider = (getattr(args, "provider", None) or settings.provider).lower()
    db = Database("marketpulse_demo.db") if provider == "demo" else Database()

    if args.cmd == "add":
        for s in args.symbols:
            db.add_symbol(s)
        print("Watchlist:", ", ".join(db.get_watchlist()))
    elif args.cmd == "remove":
        for s in args.symbols:
            db.remove_symbol(s)
        print("Watchlist:", ", ".join(db.get_watchlist()) or "(empty)")
    elif args.cmd == "list":
        print("Watchlist:", ", ".join(db.get_watchlist()) or "(empty)")
        for r in db.get_rules(active_only=False):
            print(f"  rule #{r['id']}: {r['symbol']} {r['condition']} {r['threshold']:g} {'(on)' if r['active'] else '(off)'}")
    elif args.cmd == "rule":
        rid = db.add_rule(args.symbol, args.condition, args.threshold)
        print(f"Created rule #{rid}")
    elif args.cmd == "run":
        if not db.get_watchlist():
            for s in settings.default_symbols:
                db.add_symbol(s)
            log.info("Watchlist was empty; added defaults: %s", ", ".join(settings.default_symbols))
        monitor = Monitor(db, get_provider(args.provider))
        if args.once:
            n = monitor.poll_once()
            print(f"Fetched {n} symbol(s).")
        else:
            monitor.run(args.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
