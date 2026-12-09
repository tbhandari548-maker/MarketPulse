"""Market data providers (REST API) with retries and error handling."""
from __future__ import annotations

import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone

import requests

from config import settings
from logger import get_logger

log = get_logger(__name__)


class MarketDataError(Exception):
    """Raised when price data cannot be fetched or parsed."""


@dataclass(frozen=True)
class Quote:
    symbol: str
    price: float
    prev_close: float | None
    timestamp: str  # ISO-8601 UTC

    @property
    def change_pct(self) -> float | None:
        if not self.prev_close:
            return None
        return (self.price - self.prev_close) / self.prev_close * 100


class MarketDataProvider(ABC):
    @abstractmethod
    def get_quote(self, symbol: str) -> Quote: ...


class YahooProvider(MarketDataProvider):
    """Live quotes from Yahoo Finance's public chart REST endpoint (no API key)."""

    URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0 (MarketPulse)"})

    def get_quote(self, symbol: str) -> Quote:
        url = self.URL.format(symbol=symbol)
        last_err: Exception | None = None
        for attempt in range(1, settings.max_retries + 1):
            try:
                resp = self.session.get(
                    url, params={"interval": "1m", "range": "1d"}, timeout=settings.request_timeout_sec
                )
                resp.raise_for_status()
                return self._parse(symbol, resp.json())
            except (requests.RequestException, ValueError, MarketDataError) as exc:
                last_err = exc
                log.warning("Fetch %s failed (attempt %d/%d): %s", symbol, attempt, settings.max_retries, exc)
                if attempt < settings.max_retries:
                    time.sleep(settings.retry_backoff_sec ** attempt)
        raise MarketDataError(f"Could not fetch {symbol}: {last_err}")

    @staticmethod
    def _parse(symbol: str, payload: dict) -> Quote:
        try:
            result = payload["chart"]["result"][0]
            meta = result["meta"]
            price = float(meta["regularMarketPrice"])
            prev = meta.get("chartPreviousClose") or meta.get("previousClose")
            ts = meta.get("regularMarketTime")
            when = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else datetime.now(timezone.utc)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise MarketDataError(f"Unexpected response format for {symbol}: {exc}") from exc
        return Quote(symbol, price, float(prev) if prev else None, when.isoformat(timespec="seconds"))


class DemoProvider(MarketDataProvider):
    """Offline random-walk prices - useful for demos and when the API is unreachable."""

    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self._state: dict[str, tuple[float, float]] = {}  # symbol -> (prev_close, last_price)

    def get_quote(self, symbol: str) -> Quote:
        if symbol not in self._state:
            base = self._rng.uniform(500, 3000)
            self._state[symbol] = (base, base)
        prev, last = self._state[symbol]
        last = max(1.0, last * (1 + self._rng.uniform(-0.004, 0.004)))
        self._state[symbol] = (prev, last)
        return Quote(symbol, round(last, 2), round(prev, 2), datetime.now(timezone.utc).isoformat(timespec="seconds"))


def get_provider(name: str | None = None) -> MarketDataProvider:
    name = (name or settings.provider).lower()
    if name == "yahoo":
        return YahooProvider()
    if name == "demo":
        return DemoProvider()
    raise ValueError(f"Unknown provider: {name!r} (use 'yahoo' or 'demo')")
