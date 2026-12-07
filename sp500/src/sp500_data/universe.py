"""Composición histórica del S&P 500 (fuente: fja05680/sp500, licencia MIT) y cobertura de precios.

El CSV `sp500_ticker_start_end.csv` tiene una fila por periodo en el índice: ticker, start_date, end_date (vacía
si sigue). Un mismo ticker puede tener varios periodos (salió y volvió a entrar).

Limitaciones conocidas (se miden con `coverage`):
- IB no suele tener histórico de valores que ya no cotizan (absorbidos, quebrados): sin precio, no cuentan.
- Un ticker que ya no existe puede reutilizarlo otra empresa: IB devolvería sus precios. Se marca como
  sospechoso si los precios empiezan después de que el valor saliera del índice.
- Un cambio de ticker (p. ej. FB → META) aparece como dos valores; IB solo reconoce el actual.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass


@dataclass(frozen=True)
class Period:
    ticker: str
    start: str
    end: str | None


def parse_constituents(text: str) -> list[Period]:
    reader = csv.DictReader(io.StringIO(text))
    fields = {f.strip().lower() for f in (reader.fieldnames or [])}
    if not {"ticker", "start_date", "end_date"} <= fields:
        raise ValueError("la composición necesita las columnas ticker,start_date,end_date")
    out = []
    for row in reader:
        r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not r["ticker"] or not r["start_date"]:
            continue
        out.append(Period(r["ticker"].upper(), r["start_date"][:10], r["end_date"][:10] or None))
    return out


def ib_symbol(ticker: str) -> str:
    """Ticker de la composición → símbolo de IB: las clases de acción usan espacio (BRK.B → 'BRK B')."""
    return ticker.replace(".", " ").replace("-", " ")


def members_on(periods: list[Period], day: str) -> set[str]:
    return {p.ticker for p in periods if p.start <= day and (p.end is None or day < p.end)}


@dataclass
class Coverage:
    tickers: int  # valores en el índice desde la fecha de inicio
    with_prices: int
    current_without: list[str]  # siguen en el índice y no tienen precios (revisar símbolo)
    former_without: int  # salieron y no tienen precios (lo esperable si ya no cotizan)
    suspicious: list[str]  # precios que empiezan después de salir del índice (¿otra empresa con el ticker?)
    member_days: int  # días-valor dentro del índice desde la fecha de inicio
    member_days_priced: int  # de ellos, con precio


def coverage(conn, since: str) -> Coverage:
    """Qué parte de la composición histórica tiene precios (en días-valor dentro del índice)."""
    periods = conn.execute(
        """SELECT i.id, i.ticker, m.start_date, m.end_date FROM index_membership m
           JOIN instruments i ON i.id = m.instrument_id WHERE m.end_date IS NULL OR m.end_date >= ?""",
        (since,),
    ).fetchall()
    ranges = {
        r["instrument_id"]: (r["a"], r["b"], r["n"])
        for r in conn.execute(
            "SELECT instrument_id, MIN(date) a, MAX(date) b, COUNT(*) n FROM prices_daily GROUP BY instrument_id"
        )
    }
    days = [
        r["date"]
        for r in conn.execute("SELECT DISTINCT date FROM prices_daily WHERE date >= ? ORDER BY date", (since,))
    ]
    by_id: dict[int, list] = {}
    for r in periods:
        by_id.setdefault(r["id"], []).append(r)
    current_without, suspicious = [], []
    former_without = with_prices = member_days = priced = 0
    priced_days = {}
    if days:
        for iid in ranges:
            priced_days[iid] = {
                r["date"]
                for r in conn.execute(
                    "SELECT date FROM prices_daily WHERE instrument_id = ? AND date >= ?", (iid, since)
                )
            }
    for iid, rows in by_id.items():
        ticker = rows[0]["ticker"]
        is_current = any(r["end_date"] is None for r in rows)
        if iid not in ranges:
            if is_current:
                current_without.append(ticker)
            else:
                former_without += 1
        else:
            with_prices += 1
            last_end = max((r["end_date"] for r in rows if r["end_date"]), default=None)
            if not is_current and last_end and ranges[iid][0] >= last_end:
                suspicious.append(ticker)
        for r in rows:
            start, end = max(r["start_date"], since), r["end_date"]
            inside = [d for d in days if start <= d and (end is None or d < end)]
            member_days += len(inside)
            got = priced_days.get(iid, set())
            priced += sum(1 for d in inside if d in got)
    return Coverage(
        len(by_id), with_prices, sorted(current_without), former_without, sorted(suspicious), member_days, priced
    )
