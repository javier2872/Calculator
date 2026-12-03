"""Series macro (tipos, materias primas) y calendario de bancos centrales."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from .db import _clean, _iso, utc_now


def upsert_macro_series(
    conn, code: str, name=None, currency=None, frequency=None, provider=None, provider_id=None
) -> int:
    conn.execute(
        """
        INSERT INTO macro_series (code, name, currency, frequency, provider, provider_id)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET
            name = COALESCE(excluded.name, macro_series.name),
            currency = COALESCE(excluded.currency, macro_series.currency),
            frequency = COALESCE(excluded.frequency, macro_series.frequency),
            provider = COALESCE(excluded.provider, macro_series.provider),
            provider_id = COALESCE(excluded.provider_id, macro_series.provider_id)
        """,
        (code, name, currency, frequency, provider, provider_id),
    )
    conn.commit()
    return conn.execute("SELECT id FROM macro_series WHERE code = ?", (code,)).fetchone()["id"]


def load_macro_series_csv(conn, csv_path) -> int:
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = _clean(row.get("code"))
            if code:
                upsert_macro_series(
                    conn,
                    code,
                    _clean(row.get("name")),
                    _clean(row.get("currency")),
                    _clean(row.get("frequency")),
                    _clean(row.get("provider")),
                    _clean(row.get("provider_id")),
                )
                count += 1
    return count


def upsert_macro_obs(conn, series_id: int, rows: Iterable[tuple], source: str) -> int:
    """rows: (fecha, valor). Se ignoran los valores nulos."""
    now = utc_now()
    data = [(series_id, _iso(d), float(v), source, now) for d, v in rows if v is not None]
    conn.executemany(
        """
        INSERT INTO macro_observations (series_id, date, value, source, fetched_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(series_id, date, source) DO UPDATE SET
            value = excluded.value, fetched_at = excluded.fetched_at
        """,
        data,
    )
    conn.commit()
    return len(data)


def load_cb_meetings_csv(conn, csv_path, source: str = "csv") -> int:
    """CSV con columnas: bank, meeting_date. Las fechas deben venir de la web oficial del banco."""
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            bank, d = _clean(row.get("bank")), _clean(row.get("meeting_date"))
            if bank and d:
                conn.execute(
                    "INSERT OR IGNORE INTO cb_meetings (bank, meeting_date, source) VALUES (?, ?, ?)",
                    (bank.upper(), d, source),
                )
                count += 1
    conn.commit()
    return count


def next_meetings(conn, as_of: str):
    """Próxima reunión de cada banco a partir de `as_of` (inclusive)."""
    return conn.execute(
        "SELECT bank, MIN(meeting_date) AS meeting_date FROM cb_meetings "
        "WHERE meeting_date >= ? GROUP BY bank ORDER BY meeting_date",
        (as_of,),
    ).fetchall()
