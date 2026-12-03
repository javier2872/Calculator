"""Estrategia B: momentum 12-1 + filtro del Ibex + control de volatilidad.

Reglas (parámetros FIJOS en config.STRATEGY_B; no se ajustan mirando resultados):
- Cada fin de mes, al cierre del último día: momentum 12-1 de cada acción con un año de historia
  (cierre de hace 21 sesiones / cierre de hace 252 sesiones - 1). Se eligen las `top_n` mejores, a partes iguales.
- Filtro: si el Ibex a partes iguales (construido con prices_best) está por debajo de su media de
  `market_sma` sesiones, ese mes no se invierte (liquidez).
- Control de volatilidad, cada día: inversión = mín(1, objetivo / volatilidad anualizada de las últimas
  `vol_window` sesiones de la estrategia sin escalar). Nunca hay apalancamiento.
- Ejecución: los pesos decididos al cierre de t se operan al cierre de t+1 y cuentan desde la rentabilidad
  de t+2. Coste `config.COST_PER_SIDE` sobre todo lo que se compra o vende (rotación).
- Todo en precios ajustados (adj_close). Sin datos futuros en ninguna decisión.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import config, storage

DAYS_YEAR = 252


@dataclass
class Market:
    dates: list
    tickers: list
    ids: list
    close: list            # close[k][t]: cierre ajustado con arrastre (None antes del primer dato)
    first: list            # primera sesión con dato de cada valor
    ret: list = field(default_factory=list)   # ret[k][t]: rentabilidad diaria (0 si no hay dato o antes del primero)


def load_market(conn) -> Market:
    insts = conn.execute("SELECT id, ticker FROM instruments ORDER BY ticker").fetchall()
    rows = conn.execute("SELECT instrument_id, date, adj_close FROM prices_best WHERE adj_close > 0").fetchall()
    dates = sorted({r["date"] for r in rows})
    di = {d: i for i, d in enumerate(dates)}
    idk = {r["id"]: k for k, r in enumerate(insts)}
    T, K = len(dates), len(insts)
    close = [[None] * T for _ in range(K)]
    for r in rows:
        close[idk[r["instrument_id"]]][di[r["date"]]] = r["adj_close"]
    first = []
    for k in range(K):
        f = next((t for t in range(T) if close[k][t] is not None), T)
        first.append(f)
        for t in range(f + 1, T):
            if close[k][t] is None:
                close[k][t] = close[k][t - 1]
    m = Market(dates, [r["ticker"] for r in insts], [r["id"] for r in insts], close, first)
    m.ret = [[(close[k][t] / close[k][t - 1] - 1) if t > first[k] else 0.0 for t in range(T)] for k in range(K)]
    return m


def month_ends(dates: list) -> list:
    """True en la última sesión de cada mes (la última fecha disponible nunca lo es: el mes puede no haber acabado)."""
    return [t < len(dates) - 1 and dates[t][:7] != dates[t + 1][:7] for t in range(len(dates))]


def equal_weight_index(m: Market) -> list:
    """Ibex a partes iguales: media diaria de las rentabilidades de los valores ya cotizados, acumulada."""
    T, K = len(m.dates), len(m.tickers)
    idx, v = [], 1.0
    for t in range(T):
        alive = [k for k in range(K) if t >= m.first[k]]
        v *= 1 + (sum(m.ret[k][t] for k in alive) / len(alive) if alive else 0.0)
        idx.append(v)
    return idx


def sma(series: list, n: int) -> list:
    out, s = [None] * len(series), 0.0
    for t, x in enumerate(series):
        s += x
        if t >= n:
            s -= series[t - n]
        if t >= n - 1:
            out[t] = s / n
    return out


def momentum_12_1(m: Market, t: int, lookback: int, skip: int):
    out = {}
    for k in range(len(m.tickers)):
        if t - m.first[k] >= lookback:
            out[k] = m.close[k][t - skip] / m.close[k][t - lookback] - 1
    return out


def portfolio_returns(m: Market, weights: list, cost: float) -> tuple[list, list]:
    """weights[t]: dict {k: peso} decidido al cierre de t. Devuelve (rentabilidad neta diaria, inversión diaria)."""
    T = len(m.dates)
    rets, expo, held = [], [], {}
    for t in range(T):
        new = weights[t - 2] if t >= 2 else {}
        turnover = sum(abs(new.get(k, 0.0) - held.get(k, 0.0)) for k in set(new) | set(held))
        held = new
        rets.append(sum(w * m.ret[k][t] for k, w in held.items()) - turnover * cost)
        expo.append(sum(held.values()))
    return rets, expo


@dataclass
class Result:
    market: Market
    dates: list
    targets: dict          # fecha de decisión (fin de mes) -> [(k, peso, momentum, puesto)]
    filter_on: list        # por día: 1 si el filtro permite invertir
    scale: list            # por día: fracción invertida por el control de volatilidad
    weights: list          # por día: pesos finales decididos al cierre
    ret: list              # rentabilidad neta diaria
    exposure: list         # inversión efectiva diaria
    ranking_now: list      # ranking provisional con la última fecha disponible [(k, momentum)]
    index_now: tuple       # (valor del índice, su media) en la última fecha


def run(m: Market, params: dict | None = None, cost: float | None = None) -> Result:
    p = params or config.STRATEGY_B["params"]
    cost = config.COST_PER_SIDE if cost is None else cost
    T = len(m.dates)
    me = month_ends(m.dates)
    idx = equal_weight_index(m)
    idx_sma = sma(idx, p["market_sma"])
    base, targets, filt = [], {}, []
    cur, cur_on = {}, 1
    for t in range(T):
        if me[t]:
            ranks = sorted(momentum_12_1(m, t, p["lookback"], p["skip"]).items(), key=lambda x: -x[1])
            cur_on = 1 if idx_sma[t] is None or idx[t] > idx_sma[t] else 0
            sel = ranks[:p["top_n"]] if len(ranks) >= p["top_n"] else []
            targets[m.dates[t]] = [(k, 1 / p["top_n"], mom, i + 1) for i, (k, mom) in enumerate(sel)]
            cur = {k: 1 / p["top_n"] for k, _ in sel} if cur_on else {}
        base.append(cur)
        filt.append(cur_on)
    raw, _ = portfolio_returns(m, base, cost)
    n = p["vol_window"]
    scale = [1.0] * T
    for t in range(n, T):
        w = raw[t - n + 1:t + 1]
        mu = sum(w) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in w) / n) * math.sqrt(DAYS_YEAR)
        scale[t] = min(p["max_exposure"], p["vol_target"] / sd) if sd > 0 else p["max_exposure"]
    weights = [{k: w * scale[t] for k, w in base[t].items()} for t in range(T)]
    ret, expo = portfolio_returns(m, weights, cost)
    last = T - 1
    ranking_now = sorted(momentum_12_1(m, last, p["lookback"], p["skip"]).items(), key=lambda x: -x[1])
    return Result(m, m.dates, targets, filt, scale, weights, ret, expo, ranking_now, (idx[last], idx_sma[last]))


def buy_and_hold(m: Market, cost: float | None = None) -> list:
    cost = config.COST_PER_SIDE if cost is None else cost
    K = len(m.tickers)
    weights = []
    for t in range(len(m.dates)):
        alive = [k for k in range(K) if t >= m.first[k]]
        weights.append({k: 1 / len(alive) for k in alive} if alive else {})
    return portfolio_returns(m, weights, cost)[0]


def stats(rets: list) -> dict:
    if len(rets) < 2:
        return {"cagr": None, "sharpe": None, "mdd": None, "total": None}
    v, peak, mdd = 1.0, 1.0, 0.0
    for r in rets:
        v *= 1 + r
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    mu = sum(rets) / len(rets)
    sd = math.sqrt(sum((x - mu) ** 2 for x in rets) / len(rets))
    return {"cagr": v ** (DAYS_YEAR / len(rets)) - 1, "sharpe": mu / sd * math.sqrt(DAYS_YEAR) if sd else None,
            "mdd": mdd, "total": v - 1}


def window_return(dates: list, rets: list, start: str, end: str) -> float:
    v = 1.0
    for d, r in zip(dates, rets):
        if start <= d <= end:
            v *= 1 + r
    return v - 1


def save(conn, res: Result, name: str, version: str) -> dict:
    m = res.market
    conn.execute("DELETE FROM portfolio_targets WHERE strategy = ? AND version = ?", (name, version))
    conn.execute("DELETE FROM portfolio_daily WHERE strategy = ? AND version = ?", (name, version))
    now = storage.utc_now()
    conn.executemany(
        "INSERT INTO portfolio_targets (strategy, version, date, instrument_id, weight, score, rank, filter_on, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(name, version, d, m.ids[k], w, mom, rk, res.filter_on[res.dates.index(d)], now)
         for d, sel in res.targets.items() for k, w, mom, rk in sel])
    nav, rows = 1.0, []
    for t, d in enumerate(res.dates):
        nav *= 1 + res.ret[t]
        rows.append((name, version, d, res.filter_on[t], res.scale[t], res.exposure[t], res.ret[t], nav))
    conn.executemany(
        "INSERT INTO portfolio_daily (strategy, version, date, filter_on, vol_scale, exposure, ret_net, nav)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    return {"days": len(rows), "rebalances": len(res.targets), "months_in_cash": sum(
        1 for d in res.targets if not res.filter_on[res.dates.index(d)])}
