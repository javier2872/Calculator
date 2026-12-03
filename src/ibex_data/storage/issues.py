"""Revisión de las incidencias de calidad."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from .db import _clean, utc_now


ISSUE_STATUSES = ("open", "real_event", "data_defect", "ignored")


def review_issue(conn, ticker: str, date_: str, status: str, note: Optional[str] = None,
                 check: Optional[str] = None) -> int:
    """Marca como revisadas las incidencias de `ticker` en `date_` (opcionalmente solo `check`).

    Devuelve cuántas filas ha cambiado.
    """
    if status not in ISSUE_STATUSES:
        raise ValueError(f"Estado no válido: {status!r}. Usa uno de {ISSUE_STATUSES}")
    cur = conn.execute(
        """
        UPDATE quality_issues SET status = ?, note = ?, reviewed_at = ?
        WHERE date = ? AND (? IS NULL OR check_name = ?)
          AND instrument_id = (SELECT id FROM instruments WHERE ticker = ?)
        """,
        (status, note, utc_now() if status != "open" else None, date_, check, check, ticker),
    )
    conn.commit()
    return cur.rowcount


def load_reviews_csv(conn, csv_path) -> tuple[int, list[str]]:
    """CSV: ticker,date,check,status,note. Devuelve (aplicadas, líneas sin incidencia asociada)."""
    applied, missing = 0, []
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ticker, d = _clean(row.get("ticker")), _clean(row.get("date"))
            if not ticker or not d:
                continue
            n = review_issue(conn, ticker, d, _clean(row.get("status")) or "open",
                             _clean(row.get("note")), _clean(row.get("check")))
            if n:
                applied += n
            else:
                missing.append(f"{ticker} {d} {_clean(row.get('check')) or ''}".strip())
    return applied, missing


def open_issues(conn):
    return conn.execute(
        """
        SELECT i.ticker, q.date, q.check_name, q.detail, q.source
        FROM quality_issues q JOIN instruments i ON i.id = q.instrument_id
        WHERE q.status = 'open' ORDER BY i.ticker, q.date
        """).fetchall()


def issue_counts(conn) -> dict:
    return {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) AS n FROM quality_issues GROUP BY status")}
