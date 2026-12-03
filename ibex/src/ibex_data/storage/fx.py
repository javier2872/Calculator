"""Pares de divisas y sus precios diarios."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from .db import _clean, _iso, utc_now


def upsert_fx_pair(conn, pair: str, base: str, quote: str, ib_symbol: str | None = None) -> int:
    conn.execute(
        """
        INSERT INTO fx_pairs (pair, base, quote, ib_symbol) VALUES (?, ?, ?, ?)
        ON CONFLICT(pair) DO UPDATE SET base = excluded.base, quote = excluded.quote,
                                        ib_symbol = excluded.ib_symbol
        """,
        (pair, base, quote, ib_symbol),
    )
    conn.commit()
    return conn.execute("SELECT id FROM fx_pairs WHERE pair = ?", (pair,)).fetchone()["id"]


def load_fx_pairs_csv(conn, csv_path) -> int:
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            pair = _clean(row.get("pair"))
            if not pair:
                continue
            upsert_fx_pair(
                conn,
                pair,
                _clean(row.get("base")) or pair[:3],
                _clean(row.get("quote")) or pair[3:],
                _clean(row.get("ib_symbol")),
            )
            count += 1
    return count


def upsert_fx(conn, pair_id: int, rows: Iterable[dict], source: str) -> int:
    now = utc_now()
    data = [
        (pair_id, _iso(r["date"]), r.get("open"), r.get("high"), r.get("low"), r.get("close"), source, now)
        for r in rows
    ]
    conn.executemany(
        """
        INSERT INTO fx_daily (pair_id, date, open, high, low, close, source, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(pair_id, date, source) DO UPDATE SET
            open = excluded.open, high = excluded.high, low = excluded.low,
            close = excluded.close, fetched_at = excluded.fetched_at
        """,
        data,
    )
    conn.commit()
    return len(data)


def last_fx_date(conn, pair_id: int, source: str) -> str | None:
    return conn.execute(
        "SELECT MAX(date) AS d FROM fx_daily WHERE pair_id = ? AND source = ?", (pair_id, source)
    ).fetchone()["d"]


def log_fx_fetch(
    conn, pair_id: int | None, source: str, started_at: str, rows: int, status: str, message: str = ""
) -> None:
    conn.execute(
        """INSERT INTO fx_fetch_log (pair_id, source, started_at, finished_at, rows, status, message)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (pair_id, source, started_at, utc_now(), rows, status, message),
    )
    conn.commit()
