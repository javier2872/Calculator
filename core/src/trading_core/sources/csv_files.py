"""Importación de precios y series desde archivos CSV."""

from __future__ import annotations

import csv
from pathlib import Path

from .common import _to_date


def load_macro_csv(path) -> list[tuple]:
    """CSV con columnas: date, value."""
    out = []
    with open(Path(path), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            v = (r.get("value") or "").strip()
            if v and v != ".":
                out.append((_to_date(r["date"]), float(v)))
    return out


def _num(value: str | None) -> float | None:
    value = (value or "").strip()
    return float(value) if value else None


def load_csv_rows(path) -> list[dict]:
    """Lee un CSV con columnas: date, open, high, low, close, adj_close, volume."""
    rows = []
    with open(Path(path), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            volume = _num(r.get("volume"))
            rows.append(
                {
                    "date": _to_date(r["date"]),
                    "open": _num(r.get("open")),
                    "high": _num(r.get("high")),
                    "low": _num(r.get("low")),
                    "close": _num(r.get("close")),
                    "adj_close": _num(r.get("adj_close")),
                    "volume": int(volume) if volume is not None else None,
                }
            )
    return rows
