"""Laboratorio horario: datos de 1 hora, motor con costes reales de IB y estrategias intradía.

Reglas fijadas el 2026-12-07, antes de tener los datos (ver CLAUDE.md, "Decisiones"):
- Decisión al cierre de la hora h, se opera al cierre de h+1 y la posición cuenta desde la rentabilidad de h+2
  (la misma convención que el motor diario, en horas).
- Costes por orden, como en IB: medio spread real de la hora en que se opera + comisión de 0,2 pb con un mínimo de
  2 USD por orden + 1,5 pb más si la orden es menor de 25.000 USD (lote impar). Cada par lleva 1/N del capital.
- Carry: se cobra o se paga una vez al día, en el cambio de día de Nueva York (22:00 UTC aprox.), si la posición
  sigue abierta en esa hora: (tipo de la base − tipo de la quote) / 252.
- Estrategias versión 1: (1) ruptura del rango 00-07 UTC entre 07 y 12 UTC, cierre a las 16 UTC; (2) reversión
  tras una hora mayor de 3 veces su volatilidad de 2 semanas, 4 horas; (3) Bollinger 20 h y 2 desviaciones, salida
  en la media; (4) cruce de medias de 20 y 100 horas, en largo y en corto.
- Versión 2 (2026-12-07, a petición de Javier): las reglas diarias de RSI, MACD, Ichimoku, estocástico, velas y
  carry aplicadas a velas de 1 hora, y combinaciones fijadas antes de ver resultados (ver STRATEGIES).
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Callable
from dataclasses import dataclass, field

from trading_core.indicators import rsi, sma

from . import config
from .market import load_market
from .strategies import candles as cd
from .strategies import catalog as ct
from .strategies import levels as lv

COMMISSION_BP = 0.2
MIN_COMMISSION_USD = 2.0
ODD_LOT_USD = 25_000.0
ODD_LOT_BP = 1.5
ROLLOVER_HOUR_UTC = 22
BREAKOUT_RANGE_HOURS = range(0, 7)  # velas que empiezan de 00:00 a 06:00 (rango hasta las 07:00 UTC)
BREAKOUT_ENTRY_HOURS = range(7, 12)  # se decide al cierre de las velas de 07:00 a 11:00
BREAKOUT_EXIT_HOUR = 15  # al cierre de la vela de 15:00 (16:00 UTC) se cierra
EXTREME_SIGMAS = 3.0
EXTREME_WINDOW = 240  # unas 2 semanas de horas de mercado
EXTREME_HOLD = 4
BOLL_WINDOW, BOLL_K = 20, 2.0
MA_FAST, MA_SLOW = 20, 100


@dataclass
class HourlyMarket:
    hours: list[str]  # horas UTC 'AAAA-MM-DDTHH:MM' (unión de todos los pares)
    pairs: list[str]
    base: dict[str, str]
    quote: dict[str, str]
    open: dict[str, list[float]]
    high: dict[str, list[float]]
    low: dict[str, list[float]]
    close: dict[str, list[float]]
    spread_bp: dict[str, list[float]]  # spread de la hora en puntos básicos del precio
    has_bar: dict[str, list[bool]]  # False en horas sin vela de ese par (precio arrastrado)
    carry: dict[str, list[float]] = field(default_factory=dict)  # carry diario del par (fracción), por hora
    usd_per_quote: dict[str, list[float]] = field(default_factory=dict)  # para pasar órdenes a USD


def load_hourly_market(conn) -> HourlyMarket:
    meta = {r["pair"]: r for r in conn.execute("SELECT id, pair, base, quote FROM fx_pairs ORDER BY pair").fetchall()}
    raw: dict[str, dict[str, tuple]] = {}
    for p, r in meta.items():
        rows = conn.execute(
            "SELECT ts, open, high, low, close, spread FROM fx_hourly WHERE pair_id = ? AND close > 0 ORDER BY ts",
            (r["id"],),
        ).fetchall()
        if rows:
            raw[p] = {x["ts"]: (x["open"], x["high"], x["low"], x["close"], x["spread"]) for x in rows}
    pairs = sorted(raw)
    hours = sorted({h for v in raw.values() for h in v})
    m = HourlyMarket(
        hours, pairs, {p: meta[p]["base"] for p in pairs}, {p: meta[p]["quote"] for p in pairs}, {}, {}, {}, {}, {}, {}
    )
    for p in pairs:
        o, hi, lo, c, sp, ok = [], [], [], [], [], []
        last = None
        for h in hours:
            bar = raw[p].get(h)
            if bar is not None:
                last = bar
            if last is None:  # antes de la primera vela: se rellena con la primera disponible
                last = raw[p][min(raw[p])]
            bo, bh, bl, bc, bs = last
            fresh = bar is not None
            o.append(bo if fresh and bo else bc)
            hi.append(bh if fresh and bh else bc)
            lo.append(bl if fresh and bl else bc)
            c.append(bc)
            sp.append((bs / bc * 1e4) if bs and bc else config.DEFAULT_COST_BP * 2)
            ok.append(fresh)
        m.open[p], m.high[p], m.low[p], m.close[p], m.spread_bp[p], m.has_bar[p] = o, hi, lo, c, sp, ok
    _attach_carry_and_usd(conn, m)
    return m


def _attach_carry_and_usd(conn, m: HourlyMarket) -> None:
    daily = load_market(conn)
    dates = daily.dates
    for p in m.pairs:
        rb, rq = daily.rate.get(m.base[p]) or [], daily.rate.get(m.quote[p]) or []
        out = []
        for h in m.hours:
            i = bisect.bisect_right(dates, h[:10]) - 1
            a = rb[i] if 0 <= i < len(rb) else None
            b = rq[i] if 0 <= i < len(rq) else None
            out.append((a - b) / 100 / 252 if a is not None and b is not None else 0.0)
        m.carry[p] = out
        # valor en USD de una unidad de la moneda quote: 1 si es USD; 1/precio si el par es USDxxx
        m.usd_per_quote[p] = [1.0 if m.quote[p] == "USD" else 1 / x for x in m.close[p]]


# ------------------------------------------------------------------ estrategias (posición por hora: +1, 0, −1)
def london_breakout(m: HourlyMarket, p: str) -> list[float]:
    hi, lo, c = m.high[p], m.low[p], m.close[p]
    pos, out = 0.0, []
    day, rng_hi, rng_lo, traded = "", -math.inf, math.inf, False
    for t, ts in enumerate(m.hours):
        d, hour = ts[:10], int(ts[11:13])
        if d != day:
            day, rng_hi, rng_lo, traded, pos = d, -math.inf, math.inf, False, 0.0
        if hour in BREAKOUT_RANGE_HOURS and m.has_bar[p][t]:
            rng_hi, rng_lo = max(rng_hi, hi[t]), min(rng_lo, lo[t])
        elif hour in BREAKOUT_ENTRY_HOURS and not traded and rng_hi > rng_lo:
            if c[t] > rng_hi:
                pos, traded = 1.0, True
            elif c[t] < rng_lo:
                pos, traded = -1.0, True
        if hour >= BREAKOUT_EXIT_HOUR:
            pos = 0.0
        out.append(pos)
    return out


def extreme_reversal(m: HourlyMarket, p: str) -> list[float]:
    c = m.close[p]
    r = [0.0] + [c[t] / c[t - 1] - 1 for t in range(1, len(c))]
    out, pos, left = [], 0.0, 0
    s, s2 = 0.0, 0.0
    for t in range(len(c)):
        if t > EXTREME_WINDOW:  # volatilidad de las horas anteriores (sin incluir la de ahora)
            old = r[t - EXTREME_WINDOW - 1]
            s, s2 = s - old, s2 - old * old
        sd = math.sqrt(max(s2 / EXTREME_WINDOW - (s / EXTREME_WINDOW) ** 2, 0.0)) if t > EXTREME_WINDOW else 0.0
        if left > 0:
            left -= 1
            if left == 0:
                pos = 0.0
        if sd > 0 and m.has_bar[p][t] and abs(r[t]) > EXTREME_SIGMAS * sd:
            pos, left = (-1.0 if r[t] > 0 else 1.0), EXTREME_HOLD
        out.append(pos)
        s, s2 = s + r[t], s2 + r[t] * r[t]
    return out


def bollinger_reversion(m: HourlyMarket, p: str) -> list[float]:
    c = m.close[p]
    mid = sma(c, BOLL_WINDOW)
    out, pos = [], 0.0
    for t in range(len(c)):
        if mid[t] is None:
            out.append(0.0)
            continue
        w = c[t - BOLL_WINDOW + 1 : t + 1]
        sd = math.sqrt(sum((x - mid[t]) ** 2 for x in w) / BOLL_WINDOW)
        if pos > 0 and c[t] >= mid[t] or pos < 0 and c[t] <= mid[t]:
            pos = 0.0
        if pos == 0 and sd > 0:
            if c[t] < mid[t] - BOLL_K * sd:
                pos = 1.0
            elif c[t] > mid[t] + BOLL_K * sd:
                pos = -1.0
        out.append(pos)
    return out


def ma_cross(m: HourlyMarket, p: str) -> list[float]:
    c = m.close[p]
    f, s = sma(c, MA_FAST), sma(c, MA_SLOW)
    return [0.0 if f[t] is None or s[t] is None else (1.0 if f[t] > s[t] else -1.0) for t in range(len(c))]


# ------------------------------------------------------------------ versión 2 (2026-12-07): indicadores, velas,
# carry y combinaciones. Las MISMAS reglas que el laboratorio diario (funciones de catalog.py y candles.py),
# aplicadas a velas de 1 hora. Fijadas antes de ver resultados.
REVERSAL_HOLD_HOURS = 5  # patrones de giro de velas: 5 horas (en diario eran 5 días)
DAILY_TREND_DAYS = 50  # combinación con tendencia diaria: media de 50 cierres diarios


def _c(fn):
    """Regla diaria de catalog.py (precio de cierre) aplicada a las velas de 1 hora."""

    def f(m: HourlyMarket, p: str) -> list[float]:
        return fn(m.close[p], m.hours)

    return f


def _ohlc(m: HourlyMarket, p: str):
    return m.open[p], m.high[p], m.low[p], m.close[p]


def candle_reversal(pattern):
    def f(m: HourlyMarket, p: str) -> list[float]:
        return cd.hold(pattern(*_ohlc(m, p)), REVERSAL_HOLD_HOURS)

    return f


def candle_state(indicator):
    def f(m: HourlyMarket, p: str) -> list[float]:
        return indicator(*_ohlc(m, p))

    return f


def _reversals(m: HourlyMarket, p: str) -> list[float]:
    return cd.combine(cd.engulfing(*_ohlc(m, p)), cd.stars(*_ohlc(m, p)))


def carry_sign(m: HourlyMarket, p: str) -> list[float]:
    """+1 si el par cobra carry en largo, −1 si lo cobra en corto, 0 sin tipos."""
    return [0.0 if x == 0 else (1.0 if x > 0 else -1.0) for x in m.carry[p]]


def carry_by_pair(m: HourlyMarket, p: str) -> list[float]:
    return carry_sign(m, p)


def carry_candle_entry(m: HourlyMarket, p: str) -> list[float]:
    car, ev = carry_sign(m, p), _reversals(m, p)
    return cd.hold([e if e != 0 and e == car[t] else 0.0 for t, e in enumerate(ev)], REVERSAL_HOLD_HOURS)


def carry_filtered(*rules):
    """Carry por par, fuera de ese par mientras alguna de las reglas vaya en contra del carry."""

    def f(m: HourlyMarket, p: str) -> list[float]:
        car = carry_sign(m, p)
        sigs = [rule(m, p) for rule in rules]
        return [0.0 if any(s[t] == -car[t] != 0 for s in sigs) else car[t] for t in range(len(car))]

    return f


def agree(*rules):
    """Combinación por confirmación: largo si todas las reglas dicen largo, corto si todas dicen corto."""

    def f(m: HourlyMarket, p: str) -> list[float]:
        sigs = [rule(m, p) for rule in rules]
        out = []
        for t in range(len(m.hours)):
            xs = [s[t] for s in sigs]
            out.append(1.0 if all(x > 0 for x in xs) else (-1.0 if all(x < 0 for x in xs) else 0.0))
        return out

    return f


def rsi_side(m: HourlyMarket, p: str) -> list[float]:
    """RSI 14 como confirmación de tendencia: +1 por encima de 50, −1 por debajo."""
    r = rsi(m.close[p], 14)
    return [0.0 if x is None else (1.0 if x > 50 else (-1.0 if x < 50 else 0.0)) for x in r]


def candles_confirmed(rule):
    """Envolventes y estrellas solo en el sentido de `rule`, mantenidas 5 horas."""

    def f(m: HourlyMarket, p: str) -> list[float]:
        ev, sig = _reversals(m, p), rule(m, p)
        return cd.hold([e if e != 0 and e == sig[t] else 0.0 for t, e in enumerate(ev)], REVERSAL_HOLD_HOURS)

    return f


def daily_trend_rsi_entry(m: HourlyMarket, p: str) -> list[float]:
    """Tendencia diaria (cierre del día anterior frente a su media de 50 días) + entrada horaria con RSI 14:
    en tendencia alcista compra con RSI < 30 y sale con RSI > 50; en bajista vende con RSI > 70 y sale con < 50."""
    c = m.close[p]
    last_close: dict[str, float] = {}
    for h, x in zip(m.hours, c):
        last_close[h[:10]] = x
    days = sorted(last_close)
    closes = [last_close[d] for d in days]
    avg = sma(closes, DAILY_TREND_DAYS)
    trend_by_day = {}
    for i, d in enumerate(days):  # para el día d se usa el día anterior (ya cerrado)
        j = i - 1
        trend_by_day[d] = 0.0 if j < 0 or avg[j] is None else (1.0 if closes[j] > avg[j] else -1.0)
    r = rsi(c, 14)
    pos, out = 0.0, []
    for t, h in enumerate(m.hours):
        tr = trend_by_day[h[:10]]
        x = r[t]
        if pos > 0 and (x is not None and x > 50 or tr < 0) or pos < 0 and (x is not None and x < 50 or tr > 0):
            pos = 0.0
        if pos == 0 and x is not None:
            if tr > 0 and x < 30:
                pos = 1.0
            elif tr < 0 and x > 70:
                pos = -1.0
        out.append(pos)
    return out


SR_LOOKBACK_HOURS = 480  # 20 días de horas de mercado


def sr_rule(name: str):
    """Regla de soportes y resistencias de levels.py sobre las velas de 1 hora (pivotes del día UTC anterior)."""

    def f(m: HourlyMarket, p: str) -> list[float]:
        o, hi, lo, c = _ohlc(m, p)
        days = [x[:10] for x in m.hours]
        if name == "horizontal":
            return lv.horizontal_levels(o, hi, lo, c, days, SR_LOOKBACK_HOURS)
        if name == "round":
            return lv.round_numbers(o, hi, lo, c, days, lv.round_step(p))
        return getattr(lv, name)(o, hi, lo, c, days)

    return f


_rsi, _macd, _ichi = _c(ct.rev_rsi14), _c(ct.trend_macd), _c(ct.trend_ichimoku)
_stoch, _boll = _c(ct.rev_stochastic), _c(ct.rev_bollinger)

# (nombre, familia, regla). Versión 1: las 4 primeras. Versión 2: las 22 siguientes. Versión 3: 5 de soportes.
STRATEGIES: list[tuple[str, str, Callable[[HourlyMarket, str], list[float]]]] = [
    ("Ruptura del rango asiático (Londres)", "Intradía", london_breakout),
    ("Reversión tras hora extrema (3σ, 4 h)", "Intradía", extreme_reversal),
    ("Bollinger 20 h, 2σ (reversión)", "Intradía", bollinger_reversion),
    ("Cruce de medias 20/100 h", "Intradía", ma_cross),
    ("RSI 14 (30/70)", "Indicadores", _rsi),
    ("MACD 12/26/9", "Indicadores", _macd),
    ("Ichimoku 9/26/52", "Indicadores", _ichi),
    ("Estocástico 14 (20/80)", "Indicadores", _stoch),
    ("Velas: envolvente (5 h)", "Velas", candle_reversal(cd.engulfing)),
    ("Velas: estrella mañana/tarde (5 h)", "Velas", candle_reversal(cd.stars)),
    ("Velas: martillo / estrella fugaz (5 h)", "Velas", candle_reversal(cd.hammers)),
    ("Velas: Qstick 8/8", "Velas", candle_state(cd.qstick)),
    ("Velas: momentum de cuerpos 14", "Velas", candle_state(cd.body_momentum)),
    ("Carry por pares (referencia)", "Carry", carry_by_pair),
    ("Carry con entrada por velas", "Carry", carry_candle_entry),
    ("Carry filtrado por RSI", "Carry", carry_filtered(_rsi)),
    ("Carry filtrado por MACD", "Carry", carry_filtered(_macd)),
    ("Carry filtrado por Ichimoku", "Carry", carry_filtered(_ichi)),
    ("Carry filtrado por Bollinger", "Carry", carry_filtered(_boll)),
    ("RSI + MACD (confirmación)", "Combinadas", agree(rsi_side, _macd)),
    ("MACD + Ichimoku", "Combinadas", agree(_macd, _ichi)),
    ("RSI + Ichimoku (confirmación)", "Combinadas", agree(rsi_side, _ichi)),
    ("Velas confirmadas por MACD", "Combinadas", candles_confirmed(_macd)),
    ("Velas confirmadas por Ichimoku", "Combinadas", candles_confirmed(_ichi)),
    ("Carry + MACD + Ichimoku", "Combinadas", carry_filtered(_macd, _ichi)),
    ("Tendencia diaria + entrada RSI horaria", "Combinadas", daily_trend_rsi_entry),
    # versión 3 (2026-12-07): soportes y resistencias
    ("Pivotes diarios: rebote en S1/R1", "Soportes", sr_rule("pivot_rebound")),
    ("Pivotes diarios: ruptura de R1/S1", "Soportes", sr_rule("pivot_breakout")),
    ("Soportes y resistencias horizontales (480 h)", "Soportes", sr_rule("horizontal")),
    ("Retroceso de Fibonacci 61,8 %", "Soportes", sr_rule("fibonacci")),
    ("Números redondos (,00 y ,50)", "Soportes", sr_rule("round")),
]


# ------------------------------------------------------------------ motor
@dataclass
class HourlyResult:
    rets: list[float]  # rentabilidad neta por hora sobre el capital total
    orders: int
    cost_total: float  # suma de costes (fracción del capital)
    carry_total: float


def order_cost_frac(notional_usd: float, spread_bp: float) -> float:
    """Coste de una orden como fracción de su importe: medio spread + comisión (con mínimo) + lote impar."""
    if notional_usd <= 0:
        return 0.0
    commission = max(COMMISSION_BP / 1e4 * notional_usd, MIN_COMMISSION_USD) / notional_usd
    odd = ODD_LOT_BP / 1e4 if notional_usd < ODD_LOT_USD else 0.0
    return spread_bp / 2 / 1e4 + commission + odd


def simulate_hourly(
    m: HourlyMarket, positions: dict[str, list[float]], per_pair_usd: float, with_costs: bool = True
) -> HourlyResult:
    """`positions[p][h]`: +1/0/−1 decidido al cierre de h. Cada par lleva 1/N del capital (`per_pair_usd` cada uno).
    Con `with_costs=False` no se cobra nada (diagnóstico: ¿hay ventaja antes de costes?).

    La rentabilidad es sobre el capital total (N × per_pair_usd). La orden de cambiar de +1 a −1 mueve el doble.
    """
    n_pairs = len(positions)
    if not n_pairs:
        return HourlyResult([0.0] * len(m.hours), 0, 0.0, 0.0)
    T = len(m.hours)
    out = [0.0] * T
    orders, cost_total, carry_total = 0, 0.0, 0.0
    for p, pos in positions.items():
        c, held = m.close[p], 0.0
        for t in range(1, T):
            # decidido al cierre de t−2, operado al cierre de t−1: es la posición durante la hora t
            target = pos[t - 2] if t >= 2 else 0.0
            cost = 0.0
            if target != held:
                size = abs(target - held)  # pasar de +1 a −1 mueve el doble
                if with_costs:
                    cost = size * order_cost_frac(size * per_pair_usd, m.spread_bp[p][t - 1])
                orders += 1
                held = target
            carry = held * m.carry[p][t] if held and int(m.hours[t][11:13]) == ROLLOVER_HOUR_UTC else 0.0
            out[t] += (held * (c[t] / c[t - 1] - 1) + carry - cost) / n_pairs
            cost_total += cost / n_pairs
            carry_total += carry / n_pairs
    return HourlyResult(out, orders, cost_total, carry_total)


def eur_capital_to_usd_per_pair(m: HourlyMarket, capital_eur: float) -> float:
    """5.000 € repartidos entre los pares, en USD al último EUR/USD disponible (o 1,08 si no hay)."""
    eurusd = m.close.get("EURUSD", [1.08])[-1]
    return capital_eur * eurusd / max(len(m.pairs), 1)


# ------------------------------------------------------------------ laboratorio
@dataclass
class HourlyRow:
    name: str
    family: str
    scenario: str
    cagr: float | None
    vol: float
    sharpe: float | None
    mdd: float | None
    sharpe_in: float | None
    sharpe_out: float | None
    prob_real: float | None
    orders_year: float
    cost_year: float
    carry_year: float
    final_5000: float
    daily: list[float]


def to_daily(m: HourlyMarket, rets: list[float]) -> tuple[list[str], list[float]]:
    """Agrega la rentabilidad por hora a días UTC (compuesta), para compararla con el laboratorio diario."""
    days: list[str] = []
    out: list[float] = []
    for h, r in zip(m.hours, rets):
        d = h[:10]
        if not days or days[-1] != d:
            days.append(d)
            out.append(0.0)
        out[-1] = (1 + out[-1]) * (1 + r) - 1
    return days, out


def _vol(r: list[float]) -> float:
    if len(r) < 2:
        return 0.0
    mu = sum(r) / len(r)
    return math.sqrt(sum((x - mu) ** 2 for x in r) / len(r)) * math.sqrt(252)


def _daily_sharpe(r: list[float]) -> float:
    if len(r) < 2:
        return 0.0
    mu = sum(r) / len(r)
    sd = math.sqrt(sum((x - mu) ** 2 for x in r) / len(r))
    return mu / sd if sd else 0.0


def scenarios(m: HourlyMarket, capital_eur: float) -> list[tuple[str, float | None]]:
    """(nombre, USD por par). None = sin costes (diagnóstico: ¿hay ventaja antes de pagar nada?)."""
    return [
        (f"{capital_eur:,.0f} € sin apalancar", eur_capital_to_usd_per_pair(m, capital_eur)),
        ("25.000 USD por par", ODD_LOT_USD),
        ("Sin costes (diagnóstico)", None),
    ]


def evaluate_hourly(m: HourlyMarket, daily_trial_sharpes: list[float], capital_eur: float = 5000.0) -> list[HourlyRow]:
    from trading_core.backtest import deflated_sharpe, stats

    years = max(len(m.hours) / 6200, 1e-9)
    positions = {name: {p: fn(m, p) for p in m.pairs} for name, _, fn in STRATEGIES}
    rows: list[HourlyRow] = []
    # Listón de la suerte: con los Sharpe SIN costes (la calidad de cada regla) para los tres escenarios. Con costes,
    # las reglas que operan miles de veces llegan a Sharpe −30 e inflan artificialmente la dispersión de las pruebas.
    trials: list[float] | None = None
    order = sorted(scenarios(m, capital_eur), key=lambda x: x[1] is not None)  # primero el escenario sin costes
    for scen, per_pair in order:
        results = {}
        for name, _, _ in STRATEGIES:
            results[name] = simulate_hourly(m, positions[name], per_pair or 1.0, with_costs=per_pair is not None)
        dailies = {n: to_daily(m, r.rets) for n, r in results.items()}
        if trials is None:
            trials = list(daily_trial_sharpes) + [_daily_sharpe(d[1]) for d in dailies.values()]
        family = {n: fam for n, fam, _ in STRATEGIES}
        for name, res in results.items():
            days, d = dailies[name]
            split = days[len(days) // 2]
            ts = days.index(split)
            a, i, o = stats(d), stats(d[:ts]), stats(d[ts:])
            v = 5000.0
            for x in d:
                v *= 1 + x
            usable = len(trials) >= 2 and len(d) >= 3 and _vol(d) > 0  # sin operaciones no hay Sharpe
            prob = deflated_sharpe(d, trials) if usable else None
            rows.append(
                HourlyRow(
                    name,
                    family[name],
                    scen,
                    a["cagr"],
                    _vol(d),
                    a["sharpe"],
                    a["mdd"],
                    i["sharpe"],
                    o["sharpe"],
                    prob,
                    res.orders / years,
                    res.cost_total / years,
                    res.carry_total / years,
                    v,
                    d,
                )
            )
    return rows
