"""Base de datos SQLite del proyecto sp500-research: valores, composición del índice, precios y registro."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from importlib import resources

from trading_core.db import connect, iso_date, utc_now

from .. import config

__all__ = [
    "connect",
    "init_db",
    "upsert_instrument",
    "replace_membership",
    "instrument_rows",
    "upsert_prices",
    "upsert_benchmark",
    "last_price_date",
    "last_benchmark_date",
    "log_fetch",
    "utc_now",
]

SCHEMA = resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def upsert_instrument(conn: sqlite3.Connection, ticker: str, ib_symbol: str, name: str | None = None) -> int:
    conn.execute(
        """INSERT INTO instruments (ticker, ib_symbol, name) VALUES (?, ?, ?)
           ON CONFLICT(ticker) DO UPDATE SET name = COALESCE(excluded.name, instruments.name)""",
        (ticker, ib_symbol, name),
    )
    return conn.execute("SELECT id FROM instruments WHERE ticker = ?", (ticker,)).fetchone()["id"]


def replace_membership(conn: sqlite3.Connection, periods: Iterable[tuple[int, str, str | None]], source: str) -> int:
    """Sustituye la composición del índice por `periods` (instrument_id, inicio, fin o None)."""
    rows = [(config.INDEX_NAME, i, a, b, source) for i, a, b in periods]
    conn.execute("DELETE FROM index_membership WHERE index_name = ?", (config.INDEX_NAME,))
    conn.executemany(
        "INSERT OR REPLACE INTO index_membership (index_name, instrument_id, start_date, end_date, source) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    return len(rows)


def instrument_rows(conn: sqlite3.Connection, ticker: str | None = None, since: str | None = None) -> list:
    """Valores (con su símbolo de IB) que estuvieron en el índice en algún momento desde `since`."""
    sql = """SELECT DISTINCT i.id, i.ticker, i.ib_symbol FROM instruments i
             JOIN index_membership m ON m.instrument_id = i.id
             WHERE (? IS NULL OR i.ticker = ?) AND (? IS NULL OR m.end_date IS NULL OR m.end_date >= ?)
             ORDER BY i.ticker"""
    return conn.execute(sql, (ticker, ticker, since, since)).fetchall()


def upsert_prices(conn: sqlite3.Connection, instrument_id: int, rows: Iterable[dict], source: str) -> int:
    now = utc_now()
    data = [
        (
            instrument_id,
            iso_date(r["date"]),
            r.get("open"),
            r.get("high"),
            r.get("low"),
            r.get("close"),
            r.get("adj_close"),
            r.get("volume"),
            source,
            now,
        )
        for r in rows
        if r.get("adj_close") or r.get("close")
    ]
    conn.executemany(
        """INSERT INTO prices_daily (instrument_id, date, open, high, low, close, adj_close, volume, source,
                                     fetched_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(instrument_id, date, source) DO UPDATE SET open = excluded.open, high = excluded.high,
               low = excluded.low, close = excluded.close, adj_close = excluded.adj_close,
               volume = excluded.volume, fetched_at = excluded.fetched_at""",
        data,
    )
    conn.commit()
    return len(data)


def upsert_benchmark(conn: sqlite3.Connection, symbol: str, rows: Iterable[dict], source: str) -> int:
    now = utc_now()
    data = [(symbol, iso_date(r["date"]), r["adj_close"], source, now) for r in rows if r.get("adj_close")]
    conn.executemany(
        """INSERT INTO benchmark_daily (symbol, date, adj_close, source, fetched_at) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(symbol, date, source) DO UPDATE SET adj_close = excluded.adj_close,
               fetched_at = excluded.fetched_at""",
        data,
    )
    conn.commit()
    return len(data)


def last_price_date(conn: sqlite3.Connection, instrument_id: int, source: str) -> str | None:
    return conn.execute(
        "SELECT MAX(date) AS d FROM prices_daily WHERE instrument_id = ? AND source = ?", (instrument_id, source)
    ).fetchone()["d"]


def last_benchmark_date(conn: sqlite3.Connection, symbol: str, source: str) -> str | None:
    return conn.execute(
        "SELECT MAX(date) AS d FROM benchmark_daily WHERE symbol = ? AND source = ?", (symbol, source)
    ).fetchone()["d"]


def log_fetch(
    conn: sqlite3.Connection, item: str, source: str, started_at: str, rows: int, status: str, message: str = ""
) -> None:
    conn.execute(
        """INSERT INTO fetch_log (item, source, started_at, finished_at, rows, status, message)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (item, source, started_at, utc_now(), rows, status, message),
    )
    conn.commit()
