"""Catálogo de estrategias de divisas, con parámetros estándar de la literatura (no se ajustan a los datos).

Cada estrategia devuelve pesos decididos al cierre de cada día:
- tipo "pairs": un peso por par (+ largo, − corto), cada par con 1/N del capital;
- tipo "currencies": un peso por moneda (suman 0: largas las elegidas, cortas las contrarias), rebalanceo mensual.
Fuentes: Kaufman (tendencia, osciladores), Hilpisch (medias 42/252, reversión), Moskowitz-Ooi-Pedersen
(momentum absoluto), Connors (RSI(2)), Menkhoff et al. y Lustig et al. (momentum y carry entre monedas), PPP (valor),
Kaufman cap. 3 (patrones de velas, ver `candles.py`), Liu (*Quantitative Trading Strategies*: pairs trading,
momentum de 6 meses, cruce 3/20) y Kissell (*Algorithmic Trading Methods*: GARCH), ver `statarb.py`.

Versión del catálogo: 4 (2026-12-07). La 1 tenía las 24 primeras; la 2 añade 10 de velas y velas + carry;
la 3 añade 4 de los libros de Liu y Kissell; la 4 añade 5 de soportes y resistencias (ver `levels.py`).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from trading_core.indicators import macd, rsi, sma

from .. import config
from ..market import FxMarket
from . import candles as cd
from . import levels as lv
from . import statarb
from .engine import currency_costs, currency_returns, pair_returns, simulate, vol_scale


@dataclass
class Strategy:
    name: str
    family: str
    kind: str  # "pairs" | "currencies"
    build: Callable[[FxMarket], dict[str, list[float]]]


# ------------------------------------------------------------------ utilidades
def _roll(series: list[float], n: int, fn) -> list:
    return [fn(series[t - n + 1 : t + 1]) if t >= n - 1 else None for t in range(len(series))]


def _std(w: list[float]) -> float:
    mu = sum(w) / len(w)
    return math.sqrt(sum((x - mu) ** 2 for x in w) / len(w))


def _month_ends(dates: list[str]) -> list[bool]:
    return [t < len(dates) - 1 and dates[t][:7] != dates[t + 1][:7] for t in range(len(dates))]


def _week_ends(dates: list[str]) -> list[bool]:
    from datetime import date

    wk = [date.fromisoformat(d).isocalendar()[1] for d in dates]
    return [t < len(dates) - 1 and wk[t] != wk[t + 1] for t in range(len(dates))]


def _state(n: int, long_in, long_out, short_in, short_out) -> list[float]:
    """Posición +1/0/−1: entra con *_in(t), sale con *_out(t)."""
    pos, out = 0, []
    for t in range(n):
        if (pos == 1 and long_out(t)) or (pos == -1 and short_out(t)):
            pos = 0
        if pos == 0:
            pos = 1 if long_in(t) else (-1 if short_in(t) else 0)
        out.append(float(pos))
    return out


def _sign(x) -> float:
    return 0.0 if x is None or x == 0 else (1.0 if x > 0 else -1.0)


def _per_pair(fn: Callable[[list[float], list[str]], list[float]]) -> Callable[[FxMarket], dict]:
    def build(m: FxMarket) -> dict[str, list[float]]:
        n = len(m.pairs) or 1
        return {p: [x / n for x in fn(m.close[p], m.dates)] for p in m.pairs}

    return build


def _hold_monthly(dates: list[str], raw: list[float]) -> list[float]:
    me, cur, out = _month_ends(dates), 0.0, []
    for t, x in enumerate(raw):
        if me[t]:
            cur = x
        out.append(cur)
    return out


# ------------------------------------------------------------------ tendencia por par
def trend_sma(c, d):
    s = sma(c, 200)
    return [_sign(c[t] - s[t]) if s[t] is not None else 0.0 for t in range(len(c))]


def trend_cross(fast: int, slow: int):
    def f(c, d):
        a, b = sma(c, fast), sma(c, slow)
        return [_sign(a[t] - b[t]) if b[t] is not None else 0.0 for t in range(len(c))]

    return f


def trend_donchian(c, d):
    hi55, lo55, hi20, lo20 = _roll(c, 55, max), _roll(c, 55, min), _roll(c, 20, max), _roll(c, 20, min)

    def prev(a, t):
        return a[t - 1] if t >= 1 and a[t - 1] is not None else None

    def gt(x, y):
        return y is not None and x > y

    def lt(x, y):
        return y is not None and x < y

    n = len(c)
    return _state(
        n,
        lambda t: gt(c[t], prev(hi55, t)),
        lambda t: lt(c[t], prev(lo20, t)),
        lambda t: lt(c[t], prev(lo55, t)),
        lambda t: gt(c[t], prev(hi20, t)),
    )


def trend_macd(c, d):
    _, _, hist = macd(c, 12, 26, 9)
    return [_sign(h) for h in hist]


def trend_tsmom(n: int):
    def f(c, d):
        raw = [_sign(c[t] / c[t - n] - 1) if t >= n else 0.0 for t in range(len(c))]
        return _hold_monthly(d, raw)

    return f


def trend_supertrend(c, d):
    """Supertrend (10, 3) con ATR aproximado por el cambio absoluto de los cierres."""
    tr = [0.0] + [abs(c[t] - c[t - 1]) for t in range(1, len(c))]
    atr = sma(tr, 10)
    out, fu, fl, trend = [], None, None, 1
    for t in range(len(c)):
        if atr[t] is None:
            out.append(0.0)
            continue
        bu, bl = c[t] + 3 * atr[t], c[t] - 3 * atr[t]
        pfu, pfl = fu, fl
        fu = bu if pfu is None or bu < pfu or c[t - 1] > pfu else pfu
        fl = bl if pfl is None or bl > pfl or c[t - 1] < pfl else pfl
        if pfu is not None and pfl is not None:
            if trend == -1 and c[t] > pfu:
                trend = 1
            elif trend == 1 and c[t] < pfl:
                trend = -1
        out.append(float(trend))
    return out


def trend_kama(c, d, n: int = 10):
    fs, ss = 2 / 3, 2 / 31
    k = [None] * len(c)
    for t in range(n, len(c)):
        if k[t - 1] is None:
            k[t] = c[t]
            continue
        ch = abs(c[t] - c[t - n])
        vol = sum(abs(c[i] - c[i - 1]) for i in range(t - n + 1, t + 1))
        sc = ((ch / vol if vol else 0) * (fs - ss) + ss) ** 2
        k[t] = k[t - 1] + sc * (c[t] - k[t - 1])

    def up(t):
        return k[t] is not None and k[t - 1] is not None and k[t] > k[t - 1] * 1.0002

    def dn(t):
        return k[t] is not None and k[t - 1] is not None and k[t] < k[t - 1] * 0.9998

    return _state(len(c), up, dn, dn, up)


def trend_ichimoku(c, d):
    def mid(n):
        hi, lo = _roll(c, n, max), _roll(c, n, min)
        return [(a + b) / 2 if a is not None and b is not None else None for a, b in zip(hi, lo)]

    ten, kij, b52 = mid(9), mid(26), mid(52)
    spa = [(a + b) / 2 if a is not None and b is not None else None for a, b in zip(ten, kij)]

    def cloud(t):
        if t < 26 or spa[t - 26] is None or b52[t - 26] is None:
            return None
        return max(spa[t - 26], b52[t - 26]), min(spa[t - 26], b52[t - 26])

    def li(t):
        cl = cloud(t)
        return cl is not None and c[t] > cl[0] and ten[t] > kij[t]

    def lo(t):
        cl = cloud(t)
        return cl is not None and (c[t] < cl[1] or ten[t] < kij[t])

    def si(t):
        cl = cloud(t)
        return cl is not None and c[t] < cl[1] and ten[t] < kij[t]

    def so(t):
        cl = cloud(t)
        return cl is not None and (c[t] > cl[0] or ten[t] > kij[t])

    return _state(len(c), li, lo, si, so)


# ------------------------------------------------------------------ reversión y osciladores por par
def rev_rsi14(c, d):
    r = rsi(c, 14)
    return _state(
        len(c),
        lambda t: r[t] is not None and r[t] < 30,
        lambda t: r[t] is not None and r[t] > 50,
        lambda t: r[t] is not None and r[t] > 70,
        lambda t: r[t] is not None and r[t] < 50,
    )


def rev_connors(c, d):
    r, s200, s5 = rsi(c, 2), sma(c, 200), sma(c, 5)

    def ok(t):
        return r[t] is not None and s200[t] is not None and s5[t] is not None

    return _state(
        len(c),
        lambda t: ok(t) and r[t] < 10 and c[t] > s200[t],
        lambda t: ok(t) and c[t] > s5[t],
        lambda t: ok(t) and r[t] > 90 and c[t] < s200[t],
        lambda t: ok(t) and c[t] < s5[t],
    )


def rev_bollinger(c, d):
    m, sd = sma(c, 20), _roll(c, 20, _std)

    def ok(t):
        return m[t] is not None

    return _state(
        len(c),
        lambda t: ok(t) and c[t] < m[t] - 2 * sd[t],
        lambda t: ok(t) and c[t] > m[t],
        lambda t: ok(t) and c[t] > m[t] + 2 * sd[t],
        lambda t: ok(t) and c[t] < m[t],
    )


def rev_stochastic(c, d):
    hi, lo = _roll(c, 14, max), _roll(c, 14, min)
    k: list = [
        100 * (c[t] - lo[t]) / (hi[t] - lo[t]) if hi[t] is not None and hi[t] > lo[t] else None for t in range(len(c))
    ]
    return _state(
        len(c),
        lambda t: k[t] is not None and k[t] < 20,
        lambda t: k[t] is not None and k[t] > 50,
        lambda t: k[t] is not None and k[t] > 80,
        lambda t: k[t] is not None and k[t] < 50,
    )


def rev_hilpisch(c, d):
    m = sma(c, 25)

    def ok(t):
        return m[t] is not None

    return _state(
        len(c),
        lambda t: ok(t) and c[t] < m[t] * 0.99,
        lambda t: ok(t) and c[t] > m[t],
        lambda t: ok(t) and c[t] > m[t] * 1.01,
        lambda t: ok(t) and c[t] < m[t],
    )


def rev_weekly(c, d):
    we, cur, out = _week_ends(d), 0.0, []
    for t in range(len(c)):
        if we[t] and t >= 5:
            cur = -_sign(c[t] / c[t - 5] - 1)
        out.append(cur)
    return out


# ------------------------------------------------------------------ rankings entre monedas
def _ranking(score_fn: Callable[[FxMarket, int], dict[str, float]], contrarian: bool = False):
    """Cada fin de mes: larga en el tercio con mayor puntuación y corta en el tercio con menor (pesos ±0,5 en total)."""

    def build(m: FxMarket) -> dict[str, list[float]]:
        me = _month_ends(m.dates)
        w = {c: [0.0] * len(m.dates) for c in m.currencies}
        cur: dict[str, float] = {}
        for t in range(len(m.dates)):
            if me[t]:
                sc = {c: v for c, v in score_fn(m, t).items() if v is not None and math.isfinite(v)}
                cur = {}
                if len(sc) >= 3:
                    k = max(1, len(sc) // 3)
                    order = sorted(sc, key=lambda c: sc[c], reverse=not contrarian)
                    for c in order[:k]:
                        cur[c] = 0.5 / k
                    for c in order[-k:]:
                        cur[c] = -0.5 / k
            for c, x in cur.items():
                w[c][t] = x
        return w

    return build


def score_momentum(lookback: int, skip: int):
    def f(m: FxMarket, t: int):
        if t < lookback:
            return {}
        return {c: m.value[c][t - skip] / m.value[c][t - lookback] - 1 for c in m.currencies}

    return f


def score_carry(m: FxMarket, t: int):
    return {c: (m.rate[c][t] if m.rate.get(c) else None) for c in m.currencies}


def score_carry_momentum(m: FxMarket, t: int):
    car, mom = score_carry(m, t), score_momentum(252, 21)(m, t)
    ok = [c for c in m.currencies if car.get(c) is not None and c in mom]
    if len(ok) < 3:
        return {}
    rc = {c: i for i, c in enumerate(sorted(ok, key=lambda c: car[c]))}
    rm = {c: i for i, c in enumerate(sorted(ok, key=lambda c: mom[c]))}
    return {c: rc[c] + rm[c] for c in ok}


def score_value(m: FxMarket, t: int, years: int = 5):
    """Valor (paridad del poder adquisitivo): moneda barata si su tipo de cambio real está por debajo de su media
    de `years` años. Larga las baratas (puntuación alta = más barata)."""
    n = 252 * years
    if t < n:
        return {}
    ca: list = m.cpi.get(m.anchor) or []
    out = {}
    for c in m.currencies:
        cc: list = m.cpi.get(c) or []
        if not cc or not ca:
            continue
        window = range(t - n + 1, t + 1)
        if not all(cc[i] and ca[i] for i in window):
            continue
        logs = [math.log(m.value[c][i] * cc[i] / ca[i]) for i in window]
        out[c] = sum(logs) / len(logs) - logs[-1]
    return out


# ------------------------------------------------------------------ velas y velas + carry (por par)
def _ohlc(m: FxMarket, p: str):
    return m.open.get(p) or m.close[p], m.high.get(p) or m.close[p], m.low.get(p) or m.close[p], m.close[p]


def _per_pair_ohlc(fn: Callable[[FxMarket, str], list[float]]) -> Callable[[FxMarket], dict]:
    def build(m: FxMarket) -> dict[str, list[float]]:
        n = len(m.pairs) or 1
        return {p: [x / n for x in fn(m, p)] for p in m.pairs}

    return build


def candle_reversal(pattern):
    """Patrón de giro: posición en el sentido de la señal durante HOLD_DAYS días."""

    def f(m: FxMarket, p: str) -> list[float]:
        return cd.hold(pattern(*_ohlc(m, p)))

    return f


def candle_state(indicator):
    """Indicador continuo de velas (Qstick, momentum de cuerpos): posición = señal de cada día."""

    def f(m: FxMarket, p: str) -> list[float]:
        return indicator(*_ohlc(m, p))

    return f


def pair_carry_sign(m: FxMarket, p: str) -> list[float]:
    """+1 si el par paga carry en largo (tipo de la base > tipo de la quote), −1 si lo paga en corto, 0 sin datos."""
    rb, rq = m.rate.get(m.base[p]) or [], m.rate.get(m.quote[p]) or []
    out = []
    for t in range(len(m.dates)):
        a = rb[t] if t < len(rb) else None
        b = rq[t] if t < len(rq) else None
        out.append(_sign(a - b) if a is not None and b is not None else 0.0)
    return out


def _reversals(m: FxMarket, p: str) -> list[float]:
    o, h, lo, c = _ohlc(m, p)
    return cd.combine(cd.engulfing(o, h, lo, c), cd.stars(o, h, lo, c))


def carry_by_pair(m: FxMarket, p: str) -> list[float]:
    """Referencia: cada par en el sentido que cobra carry, siempre invertido."""
    return pair_carry_sign(m, p)


def carry_candle_entry(m: FxMarket, p: str) -> list[float]:
    """Diseño 1: el carry da la dirección y las velas el momento. Solo se toman envolventes y estrellas a favor
    del carry, y se mantienen HOLD_DAYS días."""
    car, ev = pair_carry_sign(m, p), _reversals(m, p)
    return cd.hold([e if e != 0 and e == car[t] else 0.0 for t, e in enumerate(ev)])


def carry_candle_alarm(m: FxMarket, p: str) -> list[float]:
    """Diseño 2: carry siempre invertido, pero fuera HOLD_DAYS días tras una envolvente o estrella en contra."""
    car, ev = pair_carry_sign(m, p), _reversals(m, p)
    against = cd.hold([1.0 if e != 0 and e == -car[t] else 0.0 for t, e in enumerate(ev)])
    return [0.0 if against[t] > 0 else car[t] for t in range(len(car))]


def carry_filtered(indicator):
    """Carry por par solo cuando el indicador de velas no va en contra (si va en contra, fuera)."""

    def f(m: FxMarket, p: str) -> list[float]:
        car, sig = pair_carry_sign(m, p), indicator(*_ohlc(m, p))
        return [0.0 if sig[t] == -car[t] != 0 else car[t] for t in range(len(car))]

    return f


# ------------------------------------------------------------------ soportes y resistencias (catálogo 4)
SR_LOOKBACK_DAYS = 20


def sr_rule(name: str):
    """Regla de levels.py sobre las velas diarias del par."""

    def f(m: FxMarket, p: str) -> list[float]:
        o, h, lo, c = _ohlc(m, p)
        if name == "horizontal":
            return lv.horizontal_levels(o, h, lo, c, m.dates, SR_LOOKBACK_DAYS)
        if name == "round":
            return lv.round_numbers(o, h, lo, c, m.dates, lv.round_step(p))
        return getattr(lv, name)(o, h, lo, c, m.dates)

    return f


# ------------------------------------------------------------------ libros de Liu y Kissell (catálogo 3)
# Parejas con vínculo económico, elegidas antes de mirar resultados: vecinos (AUD/NZD, NOK/SEK), refugio europeo
# (EUR/CHF) y materias primas (CAD/NOK por el petróleo, AUD/CAD).
PAIRS_TRADING = [("AUD", "NZD"), ("NOK", "SEK"), ("EUR", "CHF"), ("CAD", "NOK"), ("AUD", "CAD")]


def _pairs_trading(m: FxMarket) -> dict[str, list[float]]:
    """Pairs trading con cointegración: cada pareja con 1/5 del capital (repartido entre las dos monedas)."""
    w = {c: [0.0] * len(m.dates) for c in m.currencies}
    pairs = [(a, b) for a, b in PAIRS_TRADING if a in m.value and b in m.value]
    for a, b in pairs:
        wa, wb = statarb.pair_positions(m.value[a], m.value[b])
        for t in range(len(m.dates)):
            w[a][t] += wa[t] / len(pairs)
            w[b][t] += wb[t] / len(pairs)
    return w


def _carry_garch_target(m: FxMarket) -> dict[str, list[float]]:
    base = _ranking(score_carry)(m)
    rets, _ = simulate(base, currency_returns(m), currency_costs(m))
    sc = statarb.garch_scale(rets, m.dates, config.VOL_TARGET, config.MAX_LEVERAGE)
    return {c: [w[t] * sc[t] for t in range(len(w))] for c, w in base.items()}


def _carry_vol_target(m: FxMarket) -> dict[str, list[float]]:
    base = _ranking(score_carry)(m)
    rets, _ = simulate(base, currency_returns(m), currency_costs(m))
    sc = vol_scale(rets)
    return {c: [w[t] * sc[t] for t in range(len(w))] for c, w in base.items()}


CATALOG: list[Strategy] = [
    Strategy("Media 200", "Tendencia", "pairs", _per_pair(trend_sma)),
    Strategy("Cruce de medias 50/200", "Tendencia", "pairs", _per_pair(trend_cross(50, 200))),
    Strategy("Hilpisch: cruce de medias 42/252", "Tendencia", "pairs", _per_pair(trend_cross(42, 252))),
    Strategy("Donchian/Tortugas 55/20", "Tendencia", "pairs", _per_pair(trend_donchian)),
    Strategy("MACD 12/26/9", "Tendencia", "pairs", _per_pair(trend_macd)),
    Strategy("Supertrend (10,3)", "Tendencia", "pairs", _per_pair(trend_supertrend)),
    Strategy("KAMA 10 (Kaufman)", "Tendencia", "pairs", _per_pair(trend_kama)),
    Strategy("Ichimoku", "Tendencia", "pairs", _per_pair(trend_ichimoku)),
    Strategy("Momentum absoluto 12 meses (Moskowitz)", "Tendencia", "pairs", _per_pair(trend_tsmom(252))),
    Strategy("Momentum absoluto 3 meses", "Tendencia", "pairs", _per_pair(trend_tsmom(63))),
    Strategy("Momentum absoluto 1 mes", "Tendencia", "pairs", _per_pair(trend_tsmom(21))),
    Strategy("RSI 14 (30/70)", "Reversión", "pairs", _per_pair(rev_rsi14)),
    Strategy("Connors RSI(2) con media 200", "Reversión", "pairs", _per_pair(rev_connors)),
    Strategy("Bollinger 20,2", "Reversión", "pairs", _per_pair(rev_bollinger)),
    Strategy("Estocástico 14 (20/80)", "Reversión", "pairs", _per_pair(rev_stochastic)),
    Strategy("Hilpisch: 1 % lejos de la media 25", "Reversión", "pairs", _per_pair(rev_hilpisch)),
    Strategy("Contrario semanal", "Reversión", "pairs", _per_pair(rev_weekly)),
    Strategy("Momentum entre monedas 12-1", "Monedas", "currencies", _ranking(score_momentum(252, 21))),
    Strategy("Momentum entre monedas 3 meses", "Monedas", "currencies", _ranking(score_momentum(63, 0))),
    Strategy(
        "Reversión entre monedas 1 mes", "Monedas", "currencies", _ranking(score_momentum(21, 0), contrarian=True)
    ),
    Strategy("Carry (tipos altos frente a bajos)", "Carry", "currencies", _ranking(score_carry)),
    Strategy("Carry + momentum", "Carry", "currencies", _ranking(score_carry_momentum)),
    Strategy("Carry con control de volatilidad 10 %", "Carry", "currencies", _carry_vol_target),
    Strategy("Valor (paridad del poder adquisitivo, 5 años)", "Valor", "currencies", _ranking(score_value)),
    # versión 2 del catálogo (2026-12-04): velas (Kaufman) solas y combinadas con el carry
    Strategy("Velas: envolvente (5 días)", "Velas", "pairs", _per_pair_ohlc(candle_reversal(cd.engulfing))),
    Strategy("Velas: estrella mañana/tarde (5 días)", "Velas", "pairs", _per_pair_ohlc(candle_reversal(cd.stars))),
    Strategy(
        "Velas: martillo / estrella fugaz (5 días)",
        "Velas",
        "pairs",
        _per_pair_ohlc(candle_reversal(cd.hammers)),
    ),
    Strategy("Velas: Qstick 8/8 (Chande)", "Velas", "pairs", _per_pair_ohlc(candle_state(cd.qstick))),
    Strategy("Velas: momentum de cuerpos 14 (70/20)", "Velas", "pairs", _per_pair_ohlc(candle_state(cd.body_momentum))),
    Strategy("Carry por pares (referencia)", "Velas + carry", "pairs", _per_pair_ohlc(carry_by_pair)),
    Strategy("Carry con entrada por velas", "Velas + carry", "pairs", _per_pair_ohlc(carry_candle_entry)),
    Strategy("Carry con alarma de velas", "Velas + carry", "pairs", _per_pair_ohlc(carry_candle_alarm)),
    Strategy("Carry filtrado por Qstick", "Velas + carry", "pairs", _per_pair_ohlc(carry_filtered(cd.qstick))),
    Strategy(
        "Carry filtrado por momentum de cuerpos",
        "Velas + carry",
        "pairs",
        _per_pair_ohlc(carry_filtered(cd.body_momentum)),
    ),
    # versión 3 del catálogo (2026-12-04): Liu y Kissell
    Strategy("Pairs trading con cointegración (Liu)", "Libros", "currencies", _pairs_trading),
    Strategy("Momentum entre monedas 6 meses (Liu)", "Libros", "currencies", _ranking(score_momentum(126, 0))),
    Strategy("Cruce de medias 3/20 (Liu)", "Libros", "pairs", _per_pair(trend_cross(3, 20))),
    Strategy("Carry con control de volatilidad GARCH (Kissell)", "Libros", "currencies", _carry_garch_target),
    # versión 4 del catálogo (2026-12-07): soportes y resistencias
    Strategy("Pivotes diarios: rebote en S1/R1", "Soportes", "pairs", _per_pair_ohlc(sr_rule("pivot_rebound"))),
    Strategy("Pivotes diarios: ruptura de R1/S1", "Soportes", "pairs", _per_pair_ohlc(sr_rule("pivot_breakout"))),
    Strategy("Soportes y resistencias horizontales (20 d)", "Soportes", "pairs", _per_pair_ohlc(sr_rule("horizontal"))),
    Strategy("Retroceso de Fibonacci 61,8 %", "Soportes", "pairs", _per_pair_ohlc(sr_rule("fibonacci"))),
    Strategy("Números redondos (,00 y ,50)", "Soportes", "pairs", _per_pair_ohlc(sr_rule("round"))),
]


def run(strategy: Strategy, m: FxMarket, cost_mult: float = 1.0) -> tuple[dict, list[float], list[float]]:
    """Devuelve (pesos, rentabilidad diaria neta, inversión bruta diaria)."""
    w = strategy.build(m)
    if strategy.kind == "pairs":
        rets, costs = pair_returns(m), m.cost
    else:
        rets, costs = currency_returns(m), currency_costs(m)
    r, g = simulate(w, rets, costs, cost_mult)
    return w, r, g


__all__ = ["CATALOG", "Strategy", "run"]
