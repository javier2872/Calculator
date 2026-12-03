"""Instrumentos, composición del índice, precios diarios y registro de descargas."""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from .db import _clean, _iso, utc_now


def upsert_instrument(
    conn: sqlite3.Connection,
    ticker: str,
    ib_symbol: str | None = None,
    isin: str | None = None,
    name: str | None = None,
    exchange: str = "BME",
    currency: str = "EUR",
) -> int:
    conn.execute(
        """
        INSERT INTO instruments (ticker, ib_symbol, isin, name, exchange, currency)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(ticker) DO UPDATE SET
            ib_symbol = excluded.ib_symbol,
            isin      = COALESCE(excluded.isin, instruments.isin),
            name      = COALESCE(excluded.name, instruments.name),
            exchange  = excluded.exchange,
            currency  = excluded.currency
        """,
        (ticker, ib_symbol, isin, name, exchange, currency),
    )
    conn.commit()
    return conn.execute("SELECT id FROM instruments WHERE ticker = ?", (ticker,)).fetchone()["id"]


def set_membership(
    conn, index_name: str, instrument_id: int, start_date: str, end_date: str | None = None, source: str = "manual"
) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO index_membership
            (index_name, instrument_id, start_date, end_date, source)
        VALUES (?, ?, ?, ?, ?)
        """,
        (index_name, instrument_id, start_date, end_date, source),
    )
    conn.commit()


def upsert_prices(conn, instrument_id: int, rows: Iterable[dict], source: str, volume_scope: str = "unknown") -> int:
    now = utc_now()
    data = [
        (
            instrument_id,
            _iso(r["date"]),
            r.get("open"),
            r.get("high"),
            r.get("low"),
            r.get("close"),
            r.get("adj_close"),
            r.get("volume"),
            volume_scope,
            source,
            now,
        )
        for r in rows
    ]
    conn.executemany(
        """
        INSERT INTO prices_daily
            (instrument_id, date, open, high, low, close, adj_close, volume,
             volume_scope, source, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(instrument_id, date, source) DO UPDATE SET
            open = excluded.open, high = excluded.high, low = excluded.low,
            close = excluded.close, adj_close = excluded.adj_close,
            volume = excluded.volume, volume_scope = excluded.volume_scope,
            fetched_at = excluded.fetched_at
        """,
        data,
    )
    conn.commit()
    return len(data)


def last_date(conn, instrument_id: int, source: str) -> str | None:
    row = conn.execute(
        "SELECT MAX(date) AS d FROM prices_daily WHERE instrument_id = ? AND source = ?",
        (instrument_id, source),
    ).fetchone()
    return row["d"]


def log_fetch(
    conn, instrument_id: int | None, source: str, started_at: str, rows: int, status: str, message: str = ""
) -> None:
    conn.execute(
        """
        INSERT INTO fetch_log
            (instrument_id, source, started_at, finished_at, rows, status, message)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (instrument_id, source, started_at, utc_now(), rows, status, message),
    )
    conn.commit()


def load_universe_csv(conn, csv_path, index_name: str = "IBEX35", as_of: str | None = None) -> int:
    """Carga el universo desde CSV. La composición histórica se importa aparte."""
    as_of = as_of or date.today().isoformat()
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ticker = _clean(row.get("ticker"))
            if not ticker:
                continue
            inst_id = upsert_instrument(
                conn,
                ticker=ticker,
                ib_symbol=_clean(row.get("ib_symbol")) or ticker,
                isin=_clean(row.get("isin")),
                name=_clean(row.get("name")),
                exchange=_clean(row.get("exchange")) or "BME",
                currency=_clean(row.get("currency")) or "EUR",
            )
            set_membership(conn, index_name, inst_id, as_of)
            count += 1
    return count
