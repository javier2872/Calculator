import math

from forex_data.market import load_market
from forex_data.strategies import candles as cd
from forex_data.strategies import catalog


def bars(*ohlc):
    """Lista de velas (o, h, l, c) -> cuatro listas."""
    o, h, lo, c = (list(x) for x in zip(*ohlc))
    return o, h, lo, c


def flat(n, px=1.0, body=0.01):
    """n velas pequeñas alternas, para tener cuerpo medio de referencia."""
    out = []
    for i in range(n):
        o, c = (px, px + body) if i % 2 else (px + body, px)
        out.append((o, max(o, c) + 0.001, min(o, c) - 0.001, c))
    return out


def test_bullish_and_bearish_engulfing():
    o, h, lo, c = bars((1.05, 1.06, 1.00, 1.01), (1.00, 1.08, 0.99, 1.07))
    assert cd.engulfing(o, h, lo, c) == [0.0, 1.0]
    o, h, lo, c = bars((1.01, 1.06, 1.00, 1.05), (1.06, 1.07, 0.99, 1.00))
    assert cd.engulfing(o, h, lo, c) == [0.0, -1.0]


def test_no_engulfing_when_body_does_not_cover():
    o, h, lo, c = bars((1.05, 1.06, 1.00, 1.01), (1.02, 1.05, 1.01, 1.04))
    assert cd.engulfing(o, h, lo, c) == [0.0, 0.0]


def test_morning_and_evening_star():
    base = flat(25)
    morning = base + [(1.10, 1.10, 1.04, 1.05), (1.05, 1.052, 1.045, 1.051), (1.05, 1.11, 1.05, 1.10)]
    assert cd.stars(*bars(*morning))[-1] == 1.0
    evening = base + [(1.00, 1.06, 1.00, 1.05), (1.05, 1.052, 1.048, 1.049), (1.05, 1.05, 0.99, 1.00)]
    assert cd.stars(*bars(*evening))[-1] == -1.0


def test_hammer_after_fall_and_hanging_man_after_rise():
    falling = [(1.10 - 0.01 * i, 1.10 - 0.01 * i, 1.09 - 0.01 * i, 1.09 - 0.01 * i) for i in range(8)]
    hammer = (1.020, 1.021, 0.980, 1.021)  # mecha inferior 0,04, cuerpo 0,001, sin mecha superior
    assert cd.hammers(*bars(*falling, hammer))[-1] == 1.0
    rising = [(1.00 + 0.01 * i, 1.01 + 0.01 * i, 1.00 + 0.01 * i, 1.01 + 0.01 * i) for i in range(8)]
    assert cd.hammers(*bars(*rising, (1.090, 1.091, 1.050, 1.091)))[-1] == -1.0  # hombre colgado
    assert cd.hammers(*bars(*rising, (1.091, 1.130, 1.090, 1.090)))[-1] == -1.0  # estrella fugaz


def test_qstick_and_body_momentum_follow_white_candles():
    white = [(1.0 + 0.01 * i, 1.012 + 0.01 * i, 0.999 + 0.01 * i, 1.01 + 0.01 * i) for i in range(30)]
    black = [(1.3 - 0.01 * i, 1.301 - 0.01 * i, 1.288 - 0.01 * i, 1.29 - 0.01 * i) for i in range(30)]
    assert cd.body_momentum(*bars(*white))[-1] == 1.0
    assert cd.body_momentum(*bars(*black))[-1] == -1.0
    growing = [(1.0, 1.0 + 0.001 * i + 0.001, 1.0, 1.0 + 0.001 * i) for i in range(30)]  # cuerpos cada vez mayores
    assert cd.qstick(*bars(*growing))[-1] == 1.0


def test_hold_and_combine():
    assert cd.hold([0, 1, 0, 0, 0, 0, 0, 0], days=3) == [0, 1, 1, 1, 0, 0, 0, 0]
    assert cd.hold([1, 0, -1, 0], days=5) == [1, 1, -1, -1]
    assert cd.combine([1, 0, 1, 0], [0, -1, -1, 0]) == [1, -1, 0, 0]


def _with_candles(m):
    """Da a las velas del mercado de prueba apertura, máximo y mínimo distintos del cierre."""
    for p in m.pairs:
        c = m.close[p]
        m.open[p] = [c[0]] + c[:-1]
        m.high[p] = [max(a, b) * 1.002 for a, b in zip(m.open[p], c)]
        m.low[p] = [min(a, b) * 0.998 for a, b in zip(m.open[p], c)]
    return m


CANDLE_STRATEGIES = [s for s in catalog.CATALOG if s.family in ("Velas", "Velas + carry")]


def test_candle_strategies_run_and_respect_limits(filled):
    m = _with_candles(load_market(filled))
    assert len(CANDLE_STRATEGIES) == 10
    for s in CANDLE_STRATEGIES:
        w, r, g = catalog.run(s, m)
        assert len(r) == len(m.dates)
        assert all(math.isfinite(x) for x in r)
        assert max(g) <= 1.0 + 1e-9, s.name
    assert any(any(x != 0 for x in catalog.run(s, m)[0]["EURUSD"]) for s in CANDLE_STRATEGIES[:5])


def test_candle_strategies_do_not_look_ahead(filled):
    m = _with_candles(load_market(filled))
    cut = 1200
    before = {s.name: catalog.run(s, m)[0] for s in CANDLE_STRATEGIES}
    for d in (m.open, m.high, m.low, m.close):
        for p in m.pairs:
            d[p] = d[p][:cut] + [x * 1.5 for x in d[p][cut:]]
    for s in CANDLE_STRATEGIES:
        after = catalog.run(s, m)[0]
        for k in after:
            assert after[k][: cut - 1] == before[s.name][k][: cut - 1], s.name


def test_carry_entry_only_takes_signals_in_carry_direction(filled):
    """En la base de prueba el USD paga más que el EUR: EURUSD solo puede estar en corto."""
    m = _with_candles(load_market(filled))
    car = catalog.pair_carry_sign(m, "EURUSD")
    assert set(car) <= {0.0, -1.0} and -1.0 in car
    w = catalog.carry_candle_entry(m, "EURUSD")
    assert all(x <= 0 for x in w) and any(x < 0 for x in w)
    alarm = catalog.carry_candle_alarm(m, "EURUSD")
    assert all(x <= 0 for x in alarm)


def test_load_market_reads_ohlc(filled):
    m = load_market(filled)
    assert set(m.open) == set(m.pairs) and len(m.high["EURUSD"]) == len(m.dates)
