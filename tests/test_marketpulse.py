import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from alerts import AlertEngine, evaluate_rule
from api_client import DemoProvider, MarketDataError, Quote, YahooProvider
from database import Database
from monitor import Monitor


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.db")


def q(price, prev=100.0, symbol="TCS.NS"):
    return Quote(symbol, price, prev, "2026-12-09T10:00:00+00:00")


def test_watchlist_and_prices(db):
    db.add_symbol("tcs.ns")
    db.add_symbol("TCS.NS")  # duplicate ignored
    assert db.get_watchlist() == ["TCS.NS"]
    db.save_price("TCS.NS", 101.5, 100, "2026-12-09T10:00:00")
    db.save_price("TCS.NS", 102.5, 100, "2026-12-09T10:01:00")
    assert [p["price"] for p in db.get_prices("TCS.NS")] == [101.5, 102.5]
    assert db.latest_prices()[0]["price"] == 102.5


def test_rule_conditions():
    assert evaluate_rule({"symbol": "TCS.NS", "condition": "above", "threshold": 100}, q(101))
    assert not evaluate_rule({"symbol": "TCS.NS", "condition": "above", "threshold": 100}, q(99))
    assert evaluate_rule({"symbol": "TCS.NS", "condition": "below", "threshold": 100}, q(99))
    assert evaluate_rule({"symbol": "TCS.NS", "condition": "pct_up", "threshold": 2}, q(103))
    assert evaluate_rule({"symbol": "TCS.NS", "condition": "pct_down", "threshold": 2}, q(97))
    assert not evaluate_rule({"symbol": "INFY.NS", "condition": "above", "threshold": 1}, q(101))


def test_alert_fires_once_until_reset(db):
    db.add_rule("TCS.NS", "above", 100)
    engine = AlertEngine(db)
    assert len(engine.check(q(101))) == 1
    assert len(engine.check(q(102))) == 0  # still firing, suppressed
    assert len(engine.check(q(99))) == 0   # condition cleared
    assert len(engine.check(q(103))) == 1  # fires again
    assert len(db.get_alerts()) == 2


def test_inactive_rule_ignored(db):
    rid = db.add_rule("TCS.NS", "above", 100)
    db.set_rule_active(rid, False)
    assert AlertEngine(db).check(q(200)) == []


def test_yahoo_parse_ok_and_bad():
    payload = {"chart": {"result": [{"meta": {"regularMarketPrice": 123.4, "chartPreviousClose": 120.0, "regularMarketTime": 1765274400}}]}}
    quote = YahooProvider._parse("X", payload)
    assert quote.price == 123.4 and round(quote.change_pct, 2) == 2.83
    with pytest.raises(MarketDataError):
        YahooProvider._parse("X", {"chart": {"result": None}})


def test_monitor_survives_provider_failure(db):
    class Flaky(DemoProvider):
        def get_quote(self, symbol):
            if symbol == "BAD":
                raise MarketDataError("boom")
            return super().get_quote(symbol)

    db.add_symbol("BAD")
    db.add_symbol("GOOD")
    assert Monitor(db, Flaky(seed=1)).poll_once() == 1
    assert db.get_prices("GOOD")
