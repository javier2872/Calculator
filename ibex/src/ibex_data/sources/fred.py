"""FRED (Reserva Federal de San Luis): series macro por CSV público, sin clave."""

from __future__ import annotations

import csv

from .common import _to_date


def parse_fred_csv(text: str) -> list[tuple]:
    """Interpreta el CSV público de FRED (primera columna fecha, segunda valor; '.' = sin dato)."""
    import io

    rows = []
    reader = csv.reader(io.StringIO(text))
    next(reader, None)  # cabecera
    for rec in reader:
        if len(rec) < 2:
            continue
        raw = rec[1].strip()
        if raw in ("", "."):
            continue
        rows.append((_to_date(rec[0]), float(raw)))
    return rows


def fetch_fred(provider_id: str, timeout: int = 30) -> list[tuple]:
    """Descarga una serie de FRED sin clave (endpoint CSV público)."""
    from urllib.request import urlopen

    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={provider_id}"
    with urlopen(url, timeout=timeout) as resp:  # noqa: S310 - URL fija de FRED
        return parse_fred_csv(resp.read().decode("utf-8"))
