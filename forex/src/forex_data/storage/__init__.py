"""Almacén SQLite de forex-data: monedas, pares, precios diarios, tipos de interés e inflación."""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterable
from importlib import resources
from pathlib import Path

from trading_core.db import clean, connect, iso_date, utc_now

__all__ = [
    "SCHEMA",
    "connect",
    "init_db",
    "utc_now",
    "load_reference",
    "pair_rows",
    "upsert_fx",
    "last_fx_date",
    "upsert_macro_obs",
    "log_fetch",
    "series_rows",
]

SCHEMA = resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def load_reference(conn: sqlite3.Connection, currencies_csv, pairs_csv) -> tuple[int, int]:
    """Carga monedas (con sus series de tipos e inflación de FRED) y pares. Se puede repetir sin duplicar."""
    n_cur = n_pairs = 0
    with open(Path(currencies_csv), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = clean(row.get("code"))
            if not code:
                continue
            conn.execute(
                "INSERT INTO currencies (code, name) VALUES (?, ?)"
                " ON CONFLICT(code) DO UPDATE SET name = excluded.name",
                (code, clean(row.get("name"))),
            )
            for kind, col in (("rate", "rate_series"), ("cpi", "cpi_series")):
                pid = clean(row.get(col))
                if pid:
                    conn.execute(
                        """INSERT INTO macro_series (code, currency, kind, provider, provider_id)
                           VALUES (?, ?, ?, 'fred', ?)
                           ON CONFLICT(code) DO UPDATE SET provider_id = excluded.provider_id""",
                        (f"{kind.upper()}_{code}", code, kind, pid),
                    )
            n_cur += 1
    with open(Path(pairs_csv), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            pair = clean(row.get("pair"))
            if not pair:
                continue
            cost = clean(row.get("cost_bp"))
            conn.execute(
                """INSERT INTO fx_pairs (pair, base, quote, cost_bp) VALUES (?, ?, ?, ?)
                   ON CONFLICT(pair) DO UPDATE SET base = excluded.base, quote = excluded.quote,
                                                   cost_bp = excluded.cost_bp""",
                (
                    pair,
                    clean(row.get("base")) or pair[:3],
                    clean(row.get("quote")) or pair[3:],
                    float(cost) if cost else None,
                ),
            )
            n_pairs += 1
    conn.commit()
    return n_cur, n_pairs


def pair_rows(conn: sqlite3.Connection, pair: str | None = None) -> list:
    if pair:
        rows = conn.execute("SELECT * FROM fx_pairs WHERE pair = ?", (pair,)).fetchall()
        if not rows:
            raise SystemExit(f"Par no encontrado: {pair} (¿has ejecutado load-reference?)")
        return rows
    return conn.execute("SELECT * FROM fx_pairs ORDER BY pair").fetchall()


def series_rows(conn: sqlite3.Connection, code: str | None = None) -> list:
    q = "SELECT * FROM macro_series" + (" WHERE code = ?" if code else "") + " ORDER BY code"  # noqa: S608
    return conn.execute(q, (code,) if code else ()).fetchall()


def upsert_fx(conn: sqlite3.Connection, pair_id: int, rows: Iterable[dict], source: str) -> int:
    now = utc_now()
    data = [
        (pair_id, iso_date(r["date"]), r.get("open"), r.get("high"), r.get("low"), r.get("close"), source, now)
        for r in rows
        if r.get("close")
    ]
    conn.executemany(
        """INSERT INTO fx_daily (pair_id, date, open, high, low, close, source, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(pair_id, date, source) DO UPDATE SET open = excluded.open, high = excluded.high,
               low = excluded.low, close = excluded.close, fetched_at = excluded.fetched_at""",
        data,
    )
    conn.commit()
    return len(data)


def last_fx_date(conn: sqlite3.Connection, pair_id: int, source: str) -> str | None:
    return conn.execute(
        "SELECT MAX(date) AS d FROM fx_daily WHERE pair_id = ? AND source = ?", (pair_id, source)
    ).fetchone()["d"]


def upsert_fx_hourly(conn: sqlite3.Connection, pair_id: int, rows: Iterable[dict], source: str) -> int:
    now = utc_now()
    data = [
        (pair_id, r["ts"], r.get("open"), r.get("high"), r.get("low"), r.get("close"), r.get("spread"), source, now)
        for r in rows
        if r.get("close")
    ]
    conn.executemany(
        """INSERT INTO fx_hourly (pair_id, ts, open, high, low, close, spread, source, fetched_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(pair_id, ts, source) DO UPDATE SET open = excluded.open, high = excluded.high,
               low = excluded.low, close = excluded.close, spread = excluded.spread,
               fetched_at = excluded.fetched_at""",
        data,
    )
    conn.commit()
    return len(data)


def last_fx_ts(conn: sqlite3.Connection, pair_id: int, source: str) -> str | None:
    return conn.execute(
        "SELECT MAX(ts) AS t FROM fx_hourly WHERE pair_id = ? AND source = ?", (pair_id, source)
    ).fetchone()["t"]


def upsert_macro_obs(conn: sqlite3.Connection, series_id: int, rows: Iterable[tuple], source: str) -> int:
    now = utc_now()
    data = [(series_id, iso_date(d), float(v), source, now) for d, v in rows if v is not None]
    conn.executemany(
        """INSERT INTO macro_observations (series_id, date, value, source, fetched_at) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(series_id, date, source)
           DO UPDATE SET value = excluded.value, fetched_at = excluded.fetched_at""",
        data,
    )
    conn.commit()
    return len(data)


def log_fetch(
    conn: sqlite3.Connection, item: str, source: str, started_at: str, rows: int, status: str, message: str = ""
) -> None:
    conn.execute(
        """INSERT INTO fetch_log (item, source, started_at, finished_at, rows, status, message)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (item, source, started_at, utc_now(), rows, status, message),
    )
    conn.commit()
