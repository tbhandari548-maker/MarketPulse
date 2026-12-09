"""Central configuration for MarketPulse."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Settings:
    db_path: Path = field(default_factory=lambda: Path(os.getenv("MARKETPULSE_DB", BASE_DIR / "marketpulse.db")))
    log_path: Path = field(default_factory=lambda: Path(os.getenv("MARKETPULSE_LOG", BASE_DIR / "marketpulse.log")))
    # "yahoo" = live REST API (no key needed), "demo" = offline random-walk prices
    provider: str = os.getenv("MARKETPULSE_PROVIDER", "yahoo")
    poll_interval_sec: int = int(os.getenv("MARKETPULSE_INTERVAL", "60"))
    request_timeout_sec: int = 10
    max_retries: int = 3
    retry_backoff_sec: float = 1.5
    default_symbols: tuple = ("RELIANCE.NS", "TCS.NS", "INFY.NS", "^NSEI")


settings = Settings()
