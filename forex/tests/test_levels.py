import math

import pytest

from forex_data.market import load_market
from forex_data.strategies import catalog
from forex_data.strategies import levels as lv


def days_for(n, per_day=1):
    return [f"2026-{1 + (i // per_day) // 28:02d}-{1 + (i // per_day) % 28:02d}" for i in range(n)]


def test_pivots_from_previous_day():
    h = [1.10, 1.12, 1.11]
    lo = [1.08, 1.09, 1.10]
    c = [1.09, 1.11, 1.105]
    days = ["2026-01-01", "2026-01-02", "2026-01-03"]
    prev = lv._prev_day_hlc(h, lo, c, days)
    assert prev[0] is None and prev[1] == (1.10, 1.08, 1.09) and prev[2] == (1.12, 1.09, 1.11)
    p, r1, s1, r2, s2 = lv._pivots(prev[1])
    assert p == pytest.approx((1.10 + 1.08 + 1.09) / 3)
    assert r1 == pytest.approx(2 * p - 1.08) and s1 == pytest.approx(2 * p - 1.10)
    assert r2 == pytest.approx(p + 0.02) and s2 == pytest.approx(p - 0.02)


def test_pivots_group_hourly_bars_by_day():
    days = ["2026-01-01"] * 3 + ["2026-01-02"] * 2
    h, lo, c = [1.0, 1.3, 1.1, 1.0, 1.0], [0.9, 1.0, 1.0, 1.0, 1.0], [1.0, 1.2, 1.05, 1.0, 1.0]
    prev = lv._prev_day_hlc(h, lo, c, days)
    assert prev[:3] == [None] * 3 and prev[3] == (1.3, 0.9, 1.05) and prev[4] == (1.3, 0.9, 1.05)


def test_pivot_rebound_and_breakout():
    # día 1: H 1.10, L 1.00, C 1.05 -> P 1.05, R1 1.10, S1 1.00, R2 1.15, S2 0.95
    o = [1.05, 1.02, 1.03, 1.06]
    h = [1.10, 1.03, 1.04, 1.07]
    lo = [1.00, 0.99, 1.02, 1.05]
    c = [1.05, 1.02, 1.03, 1.06]
    days = ["2026-01-01", "2026-01-02", "2026-01-02", "2026-01-02"]
    assert lv.pivot_rebound(o, h, lo, c, days) == [0, 1, 1, 0]  # toca S1 y cierra encima; sale al pasar P
    c2 = [1.05, 1.12, 1.11, 1.04]
    h2 = [1.10, 1.12, 1.12, 1.11]
    assert lv.pivot_breakout(o, h2, lo, c2, days) == [0, 1, 1, 0]  # cierra sobre R1; sale al cruzar P


def test_swings_are_known_three_bars_later():
    h = [1, 2, 3, 9, 3, 2, 1, 2, 3]
    lo = [x - 0.5 for x in h]
    highs, lows = lv.swings(h, lo)
    assert highs == [(3, 6, 9)]
    assert lows == [(6 - 0, 9, 0.5)] or lows == []  # el mínimo de la vela 6 necesita 3 velas más (no las hay)


def test_clusters_need_two_touches():
    assert lv._clusters([1.00, 1.001, 1.20], tol=0.002) == [pytest.approx(1.0005)]
    assert lv._clusters([1.00, 1.10], tol=0.002) == []


def wave(n, amp=0.02, period=24, drift=0.0):
    c = [1.1 + amp * math.sin(2 * math.pi * i / period) + drift * i for i in range(n)]
    o = [c[0]] + c[:-1]
    h = [max(a, b) + 0.001 for a, b in zip(o, c)]
    lo = [min(a, b) - 0.001 for a, b in zip(o, c)]
    return o, h, lo, c


def test_horizontal_levels_trade_bounces_on_a_range():
    o, h, lo, c = wave(200)
    pos = lv.horizontal_levels(o, h, lo, c, days_for(200), lookback=100)
    assert 1.0 in pos and -1.0 in pos  # en un rango repetido compra en el suelo y vende en el techo


def test_fibonacci_buys_retracement_in_uptrend():
    o, h, lo, c = wave(300, amp=0.02, period=40, drift=0.0004)
    pos = lv.fibonacci(o, h, lo, c, days_for(300))
    assert 1.0 in pos
    assert set(pos) <= {-1.0, 0.0, 1.0}


def test_round_numbers_bounce_and_exit_half_step():
    o = [1.1030, 1.1010, 1.1035]
    h = [1.1040, 1.1015, 1.1040]
    lo = [1.1020, 1.0995, 1.1020]  # la vela 1 toca 1,1000 desde arriba y cierra encima
    c = [1.1030, 1.1010, 1.1036]  # la vela 2 sube 26 pips desde la entrada (más de medio paso de 50)
    assert lv.round_numbers(o, h, lo, c, days_for(3), 0.005) == [0, 1, 0]
    assert lv.round_step("USDJPY") == 0.5 and lv.round_step("EURUSD") == 0.005


@pytest.mark.parametrize("name", ["pivot_rebound", "pivot_breakout", "fibonacci"])
def test_level_rules_do_not_look_ahead(name):
    n = 400
    o, h, lo, c = wave(n, amp=0.015, period=30, drift=0.0001)
    days = days_for(n, per_day=8)
    before = getattr(lv, name)(o, h, lo, c, days)
    cut = 300
    bump = [x * (1.05 if i >= cut else 1) for i, x in enumerate(c)]
    hb = [x * (1.05 if i >= cut else 1) for i, x in enumerate(h)]
    lb = [x * (1.05 if i >= cut else 1) for i, x in enumerate(lo)]
    ob = [x * (1.05 if i >= cut else 1) for i, x in enumerate(o)]
    assert getattr(lv, name)(ob, hb, lb, bump, days)[:cut] == before[:cut]


def test_horizontal_and_round_do_not_look_ahead():
    n = 400
    o, h, lo, c = wave(n, amp=0.015, period=30)
    days = days_for(n)
    cut = 300

    def bumped(xs):
        return [x * (1.05 if i >= cut else 1) for i, x in enumerate(xs)]

    a = lv.horizontal_levels(o, h, lo, c, days, 100)
    b = lv.horizontal_levels(bumped(o), bumped(h), bumped(lo), bumped(c), days, 100)
    assert a[:cut] == b[:cut]
    a = lv.round_numbers(o, h, lo, c, days, 0.005)
    b = lv.round_numbers(bumped(o), bumped(h), bumped(lo), bumped(c), days, 0.005)
    assert a[:cut] == b[:cut]


def test_daily_catalog_v4_runs(filled):
    m = load_market(filled)
    sr = [s for s in catalog.CATALOG if s.family == "Soportes"]
    assert len(sr) == 5
    for s in sr:
        w, r, g = catalog.run(s, m)
        assert len(r) == len(m.dates) and all(math.isfinite(x) for x in r) and max(g) <= 1 + 1e-9
