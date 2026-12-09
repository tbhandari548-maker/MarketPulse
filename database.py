"""SQLite storage for watchlist, historical prices, alert rules and alert history."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from config import settings
from logger import get_logger

log = get_logger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    price REAL NOT NULL,
    prev_close REAL,
    ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_prices_symbol_ts ON prices(symbol, ts);
CREATE TABLE IF NOT EXISTS alert_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    condition TEXT NOT NULL CHECK (condition IN ('above','below','pct_up','pct_down')),
    threshold REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_id INTEGER,
    symbol TEXT NOT NULL,
    message TEXT NOT NULL,
    price REAL NOT NULL,
    ts TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: str | Path | None = None):
        self.path = str(path or settings.db_path)
        self._init_schema()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
            log.exception("Database error")
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._conn() as c:
            c.executescript(SCHEMA)

    # ---- watchlist ----
    def add_symbol(self, symbol: str) -> None:
        with self._conn() as c:
            c.execute("INSERT OR IGNORE INTO watchlist(symbol) VALUES (?)", (symbol.upper(),))

    def remove_symbol(self, symbol: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol.upper(),))

    def get_watchlist(self) -> list[str]:
        with self._conn() as c:
            return [r["symbol"] for r in c.execute("SELECT symbol FROM watchlist ORDER BY symbol")]

    # ---- prices ----
    def save_price(self, symbol: str, price: float, prev_close: float | None, ts: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO prices(symbol, price, prev_close, ts) VALUES (?,?,?,?)",
                (symbol, price, prev_close, ts),
            )

    def get_prices(self, symbol: str, limit: int = 500) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT symbol, price, prev_close, ts FROM prices WHERE symbol=? ORDER BY ts DESC, id DESC LIMIT ?",
                (symbol, limit),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def latest_prices(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                """SELECT p.symbol, p.price, p.prev_close, p.ts FROM prices p
                   JOIN (SELECT symbol, MAX(id) mid FROM prices GROUP BY symbol) m ON p.id = m.mid
                   ORDER BY p.symbol"""
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- alert rules ----
    def add_rule(self, symbol: str, condition: str, threshold: float) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO alert_rules(symbol, condition, threshold) VALUES (?,?,?)",
                (symbol.upper(), condition, float(threshold)),
            )
            return int(cur.lastrowid)

    def get_rules(self, active_only: bool = True) -> list[dict]:
        q = "SELECT * FROM alert_rules" + (" WHERE active=1" if active_only else "") + " ORDER BY id"
        with self._conn() as c:
            return [dict(r) for r in c.execute(q)]

    def set_rule_active(self, rule_id: int, active: bool) -> None:
        with self._conn() as c:
            c.execute("UPDATE alert_rules SET active=? WHERE id=?", (int(active), rule_id))

    def delete_rule(self, rule_id: int) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM alert_rules WHERE id=?", (rule_id,))

    # ---- alert history ----
    def save_alert(self, rule_id: int | None, symbol: str, message: str, price: float, ts: str) -> None:
        with self._conn() as c:
            c.execute(
                "INSERT INTO alerts(rule_id, symbol, message, price, ts) VALUES (?,?,?,?,?)",
                (rule_id, symbol, message, price, ts),
            )

    def get_alerts(self, limit: int = 100) -> list[dict]:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,))]
