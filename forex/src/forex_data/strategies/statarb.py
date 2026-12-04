"""Pairs trading con cointegración y previsión de volatilidad GARCH(1,1).

Pairs trading (Liu, *Quantitative Trading Strategies*, cap. 8), adaptado para no mirar al futuro:
- Cada día t se ajusta log(A) = α + β·log(B) por mínimos cuadrados con los últimos `PAIR_WINDOW` días (hasta t).
- Spread = residuo de hoy; z-score = spread / desviación típica de los residuos de la ventana.
- Cointegración (Engle-Granger): prueba ADF sin retardos sobre los residuos de la ventana; se acepta si el
  estadístico t es menor que `EG_CRITICAL` (valor crítico de MacKinnon al 5 % para dos variables con constante).
- Entrada solo si hay cointegración: z < −2 → largo en el spread (compra A, vende β·B); z > 2 → corto.
  Salida cuando |z| < 1 (umbrales del libro). La cobertura β se fija al entrar.

GARCH(1,1) (Kissell, *Algorithmic Trading Methods*, cap. de volatilidad):
  σ²(t+1) = ω + α·r(t)² + β·σ²(t), con ω = varianza media · (1 − α − β) (*variance targeting*).
  α y β se estiman por máxima verosimilitud en una rejilla fija, una vez al año, solo con datos pasados.
"""

from __future__ import annotations

import math

PAIR_WINDOW = 252
Z_ENTRY = 2.0
Z_EXIT = 1.0
EG_CRITICAL = -3.34
GARCH_MIN_OBS = 500
GARCH_ALPHAS = [a / 100 for a in range(2, 21)]  # 0,02 … 0,20
GARCH_BETAS = [b / 100 for b in range(70, 99)]  # 0,70 … 0,98


def _ols(x: list[float], y: list[float]) -> tuple[float, float]:
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    if sxx <= 0:
        return my, 0.0
    beta = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx
    return my - beta * mx, beta


def adf_t(e: list[float]) -> float:
    """Estadístico t de ρ en Δe(t) = ρ·e(t−1) + u (sin constante: los residuos de MCO ya tienen media 0)."""
    lag, de = e[:-1], [e[i] - e[i - 1] for i in range(1, len(e))]
    sxx = sum(v * v for v in lag)
    if sxx <= 0 or len(de) < 3:
        return 0.0
    rho = sum(a * b for a, b in zip(lag, de)) / sxx
    res = [b - rho * a for a, b in zip(lag, de)]
    s2 = sum(r * r for r in res) / (len(res) - 1)
    return rho / math.sqrt(s2 / sxx) if s2 > 0 else 0.0


def pair_positions(va: list[float], vb: list[float]) -> tuple[list[float], list[float]]:
    """Pesos diarios (sin escalar) de A y de B para el pairs trading de A frente a B."""
    la, lb = [math.log(x) for x in va], [math.log(x) for x in vb]
    n = len(la)
    wa, wb = [0.0] * n, [0.0] * n
    side, hedge = 0, 0.0
    for t in range(PAIR_WINDOW - 1, n):
        xs, ys = lb[t - PAIR_WINDOW + 1 : t + 1], la[t - PAIR_WINDOW + 1 : t + 1]
        alpha, beta = _ols(xs, ys)
        e = [y - alpha - beta * x for x, y in zip(xs, ys)]
        sd = math.sqrt(sum(v * v for v in e) / len(e))
        z = e[-1] / sd if sd > 0 else 0.0
        if side != 0 and abs(z) < Z_EXIT:
            side = 0
        if side == 0 and abs(z) > Z_ENTRY and beta > 0 and adf_t(e) < EG_CRITICAL:
            side, hedge = (1 if z < 0 else -1), beta
        if side != 0:
            g = 1 + abs(hedge)
            wa[t], wb[t] = side / g, -side * hedge / g
    return wa, wb


def _garch_loglik(r: list[float], a: float, b: float, var: float) -> float:
    w = var * (1 - a - b)
    s2, ll = var, 0.0
    for x in r:
        ll -= math.log(s2) + x * x / s2
        s2 = w + a * x * x + b * s2
    return ll


def fit_garch(r: list[float]) -> tuple[float, float, float]:
    """(ω, α, β) por máxima verosimilitud en la rejilla, con variance targeting."""
    var = sum(x * x for x in r) / len(r)
    best = (-math.inf, 0.05, 0.90)
    for a in GARCH_ALPHAS:
        for b in GARCH_BETAS:
            if a + b >= 0.999:
                continue
            ll = _garch_loglik(r, a, b, var)
            if ll > best[0]:
                best = (ll, a, b)
    _, a, b = best
    return var * (1 - a - b), a, b


def garch_scale(rets: list[float], dates: list[str], target: float, max_leverage: float) -> list[float]:
    """Factor de escala diario para volatilidad objetivo con la previsión GARCH(1,1) del día siguiente.

    Los parámetros se reestiman el primer día de cada año con todos los datos anteriores (mínimo GARCH_MIN_OBS);
    hasta la primera estimación la escala es 1.
    """
    scale = [1.0] * len(rets)
    params: tuple[float, float, float] | None = None
    s2 = 0.0
    for t in range(len(rets)):
        if t >= GARCH_MIN_OBS and (params is None or dates[t][:4] != dates[t - 1][:4]):
            params = fit_garch(rets[1:t])
            s2 = sum(x * x for x in rets[1:t]) / (t - 1)
            for x in rets[max(1, t - 60) : t]:  # calentar la recursión con los últimos días
                s2 = params[0] + params[1] * x * x + params[2] * s2
        if params is None:
            continue
        s2 = params[0] + params[1] * rets[t] ** 2 + params[2] * s2  # previsión para t+1 con datos hasta t
        sd = math.sqrt(s2 * 252)
        scale[t] = min(max_leverage, target / sd) if sd > 0 else 1.0
    return scale
