"""Alert rule evaluation (pure logic, easy to test)."""
from __future__ import annotations

from dataclasses import dataclass

from api_client import Quote
from database import Database
from logger import get_logger

log = get_logger(__name__)

CONDITIONS = ("above", "below", "pct_up", "pct_down")


@dataclass(frozen=True)
class Triggered:
    rule_id: int | None
    symbol: str
    message: str
    price: float
    ts: str


def evaluate_rule(rule: dict, quote: Quote) -> str | None:
    """Return an alert message if `rule` fires for `quote`, else None."""
    if rule["symbol"].upper() != quote.symbol.upper():
        return None
    cond, thr = rule["condition"], float(rule["threshold"])

    if cond == "above" and quote.price > thr:
        return f"{quote.symbol} is above {thr:g} (now {quote.price:g})"
    if cond == "below" and quote.price < thr:
        return f"{quote.symbol} is below {thr:g} (now {quote.price:g})"

    pct = quote.change_pct
    if pct is not None:
        if cond == "pct_up" and pct >= thr:
            return f"{quote.symbol} is up {pct:.2f}% today (limit {thr:g}%)"
        if cond == "pct_down" and pct <= -abs(thr):
            return f"{quote.symbol} is down {abs(pct):.2f}% today (limit {abs(thr):g}%)"
    return None


class AlertEngine:
    """Checks quotes against active rules and records alerts.

    A rule only re-fires after its condition has gone false once, so you do
    not get the same alert every polling cycle.
    """

    def __init__(self, db: Database):
        self.db = db
        self._firing: set[int] = set()

    def check(self, quote: Quote) -> list[Triggered]:
        fired: list[Triggered] = []
        for rule in self.db.get_rules(active_only=True):
            if rule["symbol"].upper() != quote.symbol.upper():
                continue
            message = evaluate_rule(rule, quote)
            rid = rule["id"]
            if message is None:
                self._firing.discard(rid)
                continue
            if rid in self._firing:
                continue
            self._firing.add(rid)
            self.db.save_alert(rid, quote.symbol, message, quote.price, quote.timestamp)
            log.warning("ALERT: %s", message)
            fired.append(Triggered(rid, quote.symbol, message, quote.price, quote.timestamp))
        return fired
