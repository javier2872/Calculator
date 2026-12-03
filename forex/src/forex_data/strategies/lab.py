"""Laboratorio: evalúa todo el catálogo con la misma metodología que el proyecto del Ibex.

- Periodo evaluado desde `start`; elección con [start, split) y validación con [split, fin].
- Sharpe deflactado (Bailey y López de Prado) con N = número de estrategias del catálogo.
- Sensibilidad a costes: Sharpe con los costes multiplicados por 2,5.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from trading_core.backtest import deflated_sharpe, stats, window_return

from .. import config
from ..market import FxMarket
from .catalog import CATALOG, Strategy, run


@dataclass
class LabRow:
    name: str
    family: str
    cagr: float | None
    vol: float
    sharpe: float | None
    mdd: float | None
    sharpe_in: float | None
    sharpe_out: float | None
    prob_real: float | None
    sharpe_costs_x25: float | None
    covid: float
    y2022: float
    gross: float
    rets: list[float]


def _vol(r: list[float]) -> float:
    if len(r) < 2:
        return 0.0
    mu = sum(r) / len(r)
    return math.sqrt(sum((x - mu) ** 2 for x in r) / len(r)) * math.sqrt(252)


def evaluate(
    m: FxMarket,
    strategies: list[Strategy] | None = None,
    start: str = config.EVAL_START,
    split: str = config.SPLIT_DATE,
) -> list[LabRow]:
    strategies = strategies or CATALOG
    d = m.dates
    t0 = next((t for t, x in enumerate(d) if x >= start), len(d))
    ts = next((t for t, x in enumerate(d) if x >= split), len(d))
    rows = []
    for s in strategies:
        _, r, g = run(s, m)
        _, r_costly, _ = run(s, m, cost_mult=2.5)
        a, i, o = stats(r[t0:]), stats(r[t0:ts]), stats(r[ts:])
        rows.append(
            LabRow(
                s.name,
                s.family,
                a["cagr"],
                _vol(r[t0:]),
                a["sharpe"],
                a["mdd"],
                i["sharpe"],
                o["sharpe"],
                None,
                stats(r_costly[t0:])["sharpe"],
                window_return(d, r, "2020-02-19", "2020-03-23"),
                window_return(d, r, "2022-01-01", "2022-12-31"),
                sum(g[t0:]) / max(1, len(g) - t0),
                r[t0:],
            )
        )
    daily = [_daily_sharpe(x.rets) for x in rows]
    valid = [x for x in daily if x is not None]
    for row, ds in zip(rows, daily):
        if ds is not None and len(valid) >= 2 and len(row.rets) > 2:
            row.prob_real = deflated_sharpe(row.rets, valid)
    return rows


def _daily_sharpe(r: list[float]) -> float | None:
    if len(r) < 2:
        return None
    mu = sum(r) / len(r)
    sd = math.sqrt(sum((x - mu) ** 2 for x in r) / len(r))
    return mu / sd if sd > 0 else None


def luck_threshold(rows: list[LabRow]) -> float | None:
    """Sharpe anual que daría la mejor estrategia solo por suerte, dado el número de pruebas."""
    from statistics import NormalDist

    daily = [x for x in (_daily_sharpe(r.rets) for r in rows) if x is not None]
    if len(daily) < 2:
        return None
    nd, k = NormalDist(), len(daily)
    mu = sum(daily) / k
    sd = math.sqrt(sum((x - mu) ** 2 for x in daily) / (k - 1))
    emc = 0.5772156649
    return sd * ((1 - emc) * nd.inv_cdf(1 - 1 / k) + emc * nd.inv_cdf(1 - 1 / (k * math.e))) * math.sqrt(252)
