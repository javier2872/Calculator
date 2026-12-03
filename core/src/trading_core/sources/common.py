"""Utilidades comunes de las fuentes de datos."""

from __future__ import annotations

from datetime import date, datetime


def to_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10] if "-" in text else text[:8], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Fecha no reconocida: {value!r}")


_to_date = to_date  # nombre anterior, se mantiene por compatibilidad
