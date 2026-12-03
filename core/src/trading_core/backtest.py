"""Métricas de backtest comunes: rentabilidad anual, Sharpe, caída máxima y Sharpe deflactado."""

from __future__ import annotations

import math
from statistics import NormalDist

DAYS_YEAR = 252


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
    return {
        "cagr": v ** (DAYS_YEAR / len(rets)) - 1,
        "sharpe": mu / sd * math.sqrt(DAYS_YEAR) if sd else None,
        "mdd": mdd,
        "total": v - 1,
    }


def window_return(dates: list, rets: list, start: str, end: str) -> float:
    v = 1.0
    for d, r in zip(dates, rets):
        if start <= d <= end:
            v *= 1 + r
    return v - 1


def deflated_sharpe(rets: list, trial_sharpes: list) -> float:
    """Sharpe deflactado (Bailey y López de Prado, 2014).

    Probabilidad de que el Sharpe de `rets` supere al máximo que se esperaría por azar tras probar
    `len(trial_sharpes)` estrategias. Todos los Sharpe son diarios (sin anualizar).
    """
    n, k = len(rets), len(trial_sharpes)
    if n < 3 or k < 2:
        raise ValueError("hacen falta al menos 3 rentabilidades y 2 estrategias probadas")
    nd = NormalDist()
    mu_t = sum(trial_sharpes) / k
    var_t = sum((x - mu_t) ** 2 for x in trial_sharpes) / (k - 1)
    emc = 0.5772156649
    sr0 = math.sqrt(var_t) * ((1 - emc) * nd.inv_cdf(1 - 1 / k) + emc * nd.inv_cdf(1 - 1 / (k * math.e)))
    mu = sum(rets) / n
    sd = math.sqrt(sum((x - mu) ** 2 for x in rets) / n)
    sr = mu / sd
    skew = sum((x - mu) ** 3 for x in rets) / n / sd**3
    kurt = sum((x - mu) ** 4 for x in rets) / n / sd**4
    return nd.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - skew * sr + (kurt - 1) / 4 * sr * sr))
