"""MetalCharts: CSV anuales del oro (y otros metales)."""

from __future__ import annotations

import csv
import time
from datetime import date

from .common import _to_date


def parse_metalcharts_csv(text: str) -> list[tuple]:
    """Interpreta un CSV anual de MetalCharts (date, open, high, low, close) y devuelve (fecha, cierre)."""
    import io

    reader = csv.reader(io.StringIO(text))
    header = [h.strip().lower() for h in next(reader, [])]
    if "date" not in header or "close" not in header:
        raise ValueError(f"Cabecera inesperada en MetalCharts: {header}")
    i_date, i_close = header.index("date"), header.index("close")
    rows = []
    for rec in reader:
        if len(rec) <= max(i_date, i_close):
            continue
        raw = rec[i_close].strip()
        if raw:
            rows.append((_to_date(rec[i_date]), float(raw)))
    return rows


def _http_get_text(url: str, timeout: int = 30) -> str:
    from urllib.request import Request, urlopen

    req = Request(url, headers={"User-Agent": "ibex-data/0.1"})  # noqa: S310 - URL fija de MetalCharts
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL fija de MetalCharts
        return resp.read().decode("utf-8")


def fetch_metalcharts(
    provider_id: str,
    first_year: int | None = None,
    last_year: int | None = None,
    get=None,
    pause_seconds: float | None = None,
) -> list[tuple]:
    """Descarga los CSV anuales de MetalCharts (p. ej. provider_id='xauusd' para el oro) y los une.

    Un año que no existe (404) se salta; si no llega ningún dato, es un error.
    """
    from urllib.error import HTTPError

    from .. import config

    first_year = config.METALCHARTS_FIRST_YEAR if first_year is None else first_year
    last_year = date.today().year if last_year is None else last_year
    pause = config.METALCHARTS_PAUSE_SECONDS if pause_seconds is None else pause_seconds
    get = get or _http_get_text
    rows = []
    for year in range(first_year, last_year + 1):
        url = f"https://metalcharts.org/data/{provider_id}-daily-{year}.csv"
        try:
            rows.extend(parse_metalcharts_csv(get(url)))
        except HTTPError as exc:
            if exc.code != 404:
                raise
        if pause and year < last_year:
            time.sleep(pause)
    if not rows:
        raise ValueError(f"MetalCharts no devolvió datos para {provider_id}")
    return sorted(set(rows))
