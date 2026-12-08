"""Estrategia M: momentum 6-1 del S&P 500 (la "Ranking · Momentum 6-1 (10 mejores)" del laboratorio).

Reglas (versión 1.0, fijadas el 2026-12-08, idénticas a las del laboratorio):
- Universo: valores que están en el S&P 500 en la fecha (composición histórica) y tienen precio ese día o antes
  (último precio conocido); se excluyen los de config.EXCLUDED_TICKERS (datos de IB erróneos).
- Puntuación: cierre ajustado de hace `skip` sesiones / cierre ajustado de hace `lookback` sesiones − 1, con las
  sesiones de la base; hacen falta `lookback` sesiones desde el primer precio del valor.
- Cartera: los `top_n` de mayor puntuación, cada uno con 1/top_n del capital; siempre invertida (sin filtro ni
  control de volatilidad). Si hay menos de `top_n` valores con puntuación, no se invierte.
- Calendario: se decide al cierre de la última sesión de cada mes y se opera al cierre de la sesión siguiente. Si un
  valor sale del índice a mitad de mes, se vende (su parte queda en liquidez hasta la próxima decisión).
Solo usa la biblioteca estándar (sin numpy), como el resto del paquete.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from .. import config


@dataclass
class Market:
    dates: list[str]  # sesiones de la base (todas las fechas con algún precio)
    tickers: list[str]
    prices: list[list[float | None]]  # [valor][sesión]: cierre ajustado, con el último conocido si falta un día
    first: list[int]  # primera sesión con precio de cada valor
    last: list[int]  # última sesión con precio de cada valor
    periods: dict[str, list[tuple[str, str | None]]]  # ticker → periodos (entrada, salida) en el índice

    def is_member(self, k: int, t: int) -> bool:
        d = self.dates[t]
        return any(a <= d and (b is None or d < b) for a, b in self.periods.get(self.tickers[k], []))

    def alive(self, k: int, t: int) -> bool:
        return (
            self.first[k] <= t <= self.last[k]
            and self.tickers[k] not in config.EXCLUDED_TICKERS
            and self.is_member(k, t)
        )


def load_market(conn: sqlite3.Connection) -> Market:
    dates = [r[0] for r in conn.execute("SELECT DISTINCT date FROM prices_daily ORDER BY date")]
    di = {d: i for i, d in enumerate(dates)}
    rows = conn.execute(
        """SELECT i.ticker, p.date, p.adj_close FROM prices_daily p JOIN instruments i ON i.id = p.instrument_id
           WHERE p.adj_close > 0 ORDER BY i.ticker, p.date"""
    ).fetchall()
    tickers: list[str] = []
    prices: list[list[float | None]] = []
    for ticker, d, px in rows:
        if not tickers or tickers[-1] != ticker:
            tickers.append(ticker)
            prices.append([None] * len(dates))
        prices[-1][di[d]] = px
    first, last = [], []
    for row in prices:
        idx = [t for t, p in enumerate(row) if p is not None]
        first.append(idx[0])
        last.append(idx[-1])
        for t in range(idx[0] + 1, len(dates)):
            if row[t] is None:
                row[t] = row[t - 1]
    periods: dict[str, list[tuple[str, str | None]]] = {}
    for ticker, a, b in conn.execute(
        """SELECT i.ticker, m.start_date, m.end_date FROM index_membership m
           JOIN instruments i ON i.id = m.instrument_id WHERE m.index_name = ?""",
        (config.INDEX_NAME,),
    ):
        periods.setdefault(ticker, []).append((a, b))
    return Market(dates, tickers, prices, first, last, periods)


def _last_weekday_of_month(d: str) -> bool:
    day = date.fromisoformat(d)
    nxt = day + timedelta(days=1)
    while nxt.month == day.month:
        if nxt.weekday() < 5:
            return False
        nxt += timedelta(days=1)
    return True


def decision_dates(m: Market) -> list[int]:
    """Última sesión de cada mes. La última sesión de la base cuenta si es el último día laborable del mes (un
    festivo de la bolsa en esos días, como Memorial Day, puede retrasar la decisión al mes siguiente: revisar)."""
    out = [t for t in range(len(m.dates) - 1) if m.dates[t][:7] != m.dates[t + 1][:7]]
    if m.dates and _last_weekday_of_month(m.dates[-1]):
        out.append(len(m.dates) - 1)
    return out


def score(m: Market, k: int, t: int, params: dict) -> float | None:
    lb, skip = params["lookback"], params["skip"]
    if t - lb < m.first[k]:
        return None
    a, b = m.prices[k][t - lb], m.prices[k][t - skip]
    return None if a is None or b is None else b / a - 1


def picks(m: Market, t: int, params: dict) -> list[tuple[str, float]]:
    """Los top_n valores (ticker, puntuación) elegidos al cierre de la sesión t; vacío si no hay suficientes."""
    cand = []
    for k in range(len(m.tickers)):
        if m.alive(k, t):
            s = score(m, k, t, params)
            if s is not None:
                cand.append((m.tickers[k], s))
    if len(cand) < params["top_n"]:
        return []
    cand.sort(key=lambda x: (-x[1], x[0]))
    return cand[: params["top_n"]]


@dataclass
class Decision:
    date: str  # sesión de la decisión
    picks: list[tuple[str, float]]  # elegidos ese día
    weights: dict[str, float]  # pesos que tocan HOY (sin los que han salido del índice después)
    removed: list[str]  # elegidos que ya no están en el índice (su parte va a liquidez)


def current(m: Market, params: dict) -> Decision | None:
    ds = decision_dates(m)
    if not ds:
        return None
    t = ds[-1]
    chosen = picks(m, t, params)
    now = len(m.dates) - 1
    idx = {tk: k for k, tk in enumerate(m.tickers)}
    w = 1 / params["top_n"]
    weights, removed = {}, []
    for tk, _ in chosen:
        if m.alive(idx[tk], now):
            weights[tk] = w
        else:
            removed.append(tk)
    return Decision(m.dates[t], chosen, weights, removed)


def membership_last_change(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT MAX(MAX(start_date), MAX(COALESCE(end_date, ''))) FROM index_membership WHERE index_name = ?",
        (config.INDEX_NAME,),
    ).fetchone()
    return row[0] if row and row[0] else None
