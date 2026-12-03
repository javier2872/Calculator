"""Motor de simulación de divisas.

Convenciones (las mismas que en el proyecto del Ibex):
- Los pesos se deciden al cierre de t, se operan al cierre de t+1 y cuentan desde la rentabilidad de t+2.
- Coste por lado de cada par sobre lo que se compra o vende.
- Carry: mantener un par en largo cobra (tipo de la base − tipo de la quote) / 252 cada día, y en corto lo paga.
  Si falta algún tipo, ese día el carry es 0.
"""

from __future__ import annotations

import math

from .. import config
from ..market import FxMarket

DAYS_YEAR = 252


def pair_returns(m: FxMarket, with_carry: bool = True) -> dict[str, list[float]]:
    out = {}
    for p in m.pairs:
        px = m.close[p]
        rb, rq = m.rate.get(m.base[p]), m.rate.get(m.quote[p])
        r = [0.0]
        for t in range(1, len(px)):
            carry = 0.0
            if with_carry and rb and rq and rb[t - 1] is not None and rq[t - 1] is not None:
                carry = (rb[t - 1] - rq[t - 1]) / 100 / DAYS_YEAR
            r.append(px[t] / px[t - 1] - 1 + carry)
        out[p] = r
    return out


def currency_returns(m: FxMarket, with_carry: bool = True) -> dict[str, list[float]]:
    out = {}
    for c in m.currencies:
        v, rt = m.value[c], m.rate.get(c)
        r = [0.0]
        for t in range(1, len(v)):
            carry = rt[t - 1] / 100 / DAYS_YEAR if with_carry and rt and rt[t - 1] is not None else 0.0
            r.append(v[t] / v[t - 1] - 1 + carry)
        out[c] = r
    return out


def currency_costs(m: FxMarket) -> dict[str, float]:
    """Coste por lado de mover una moneda: el de su par frente a la referencia (0 para la propia referencia)."""
    costs = {m.anchor: 0.0}
    for p in m.pairs:
        for c in (m.base[p], m.quote[p]):
            if c != m.anchor and m.anchor in (m.base[p], m.quote[p]):
                costs[c] = m.cost[p]
    return {c: costs.get(c, config.DEFAULT_COST_BP / 10000) for c in m.currencies}


def simulate(
    weights: dict[str, list[float]], rets: dict[str, list[float]], costs: dict[str, float], cost_mult: float = 1.0
) -> tuple[list[float], list[float]]:
    """Rentabilidad diaria neta e inversión bruta diaria de una cartera de pesos (por par o por moneda)."""
    keys = list(weights)
    n = len(next(iter(rets.values()))) if rets else 0
    out, gross = [0.0] * n, [0.0] * n
    held = {k: 0.0 for k in keys}
    for t in range(n):
        new = {k: (weights[k][t - 2] if t >= 2 else 0.0) for k in keys}
        turnover_cost = sum(abs(new[k] - held[k]) * costs[k] for k in keys) * cost_mult
        held = new
        out[t] = sum(held[k] * rets[k][t] for k in keys) - turnover_cost
        gross[t] = sum(abs(w) for w in held.values())
    return out, gross


def vol_scale(
    rets: list[float],
    target: float = config.VOL_TARGET,
    window: int = config.VOL_WINDOW,
    max_leverage: float = config.MAX_LEVERAGE,
) -> list[float]:
    """Factor de escala diario para que la volatilidad de las últimas `window` sesiones se acerque a `target`."""
    scale = [1.0] * len(rets)
    for t in range(window, len(rets)):
        w = rets[t - window + 1 : t + 1]
        mu = sum(w) / window
        sd = math.sqrt(sum((x - mu) ** 2 for x in w) / window) * math.sqrt(DAYS_YEAR)
        scale[t] = min(max_leverage, target / sd) if sd > 0 else 1.0
    return scale
