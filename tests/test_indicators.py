import pytest

from ibex_data.indicators import ema, macd, rsi


def test_ema_seed_is_simple_average_and_constant_series_stays_constant():
    assert ema([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]       # semilla 2; luego 2/(3+1)=0.5
    assert ema([5.0] * 10, 4)[3:] == [5.0] * 7
    assert ema([1, 2], 3) == [None, None]                                 # no hay datos suficientes


def test_ema_accepts_leading_none():
    assert ema([None, None, 1, 2, 3, 4], 3) == [None, None, None, None, 2.0, 3.0]


def test_rsi_hand_computed_example():
    # n=2: cambios +1, -0.5, +0.25. Medias iniciales: ganancia 0.5, pérdida 0.25 -> RS 2 -> RSI 66.667.
    # Siguiente (+0.25): ganancia (0.5+0.25)/2=0.375, pérdida 0.25/2=0.125 -> RS 3 -> RSI 75.
    out = rsi([10, 11, 10.5, 10.75], 2)
    assert out[:2] == [None, None]
    assert out[2] == pytest.approx(200 / 3) and out[3] == pytest.approx(75.0)


def test_rsi_extremes():
    assert rsi(list(range(1, 30)), 14)[-1] == 100.0
    assert rsi(list(range(30, 1, -1)), 14)[-1] == pytest.approx(0.0)
    assert rsi([10.0] * 30, 14)[-1] == 50.0
    assert all(v is None for v in rsi([1, 2, 3], 14))


def test_rsi_stays_between_0_and_100():
    prices = [10 + ((i * 7) % 11) - 5 + i * 0.1 for i in range(120)]
    values = [v for v in rsi(prices, 14) if v is not None]
    assert values and all(0 <= v <= 100 for v in values)


def test_macd_of_constant_is_zero_and_of_rising_series_positive():
    line, sig, hist = macd([100.0] * 60)
    assert line[25] == pytest.approx(0) and hist[-1] == pytest.approx(0)
    line, sig, hist = macd([100 + i for i in range(80)])
    assert line[-1] > 0
    assert line[24] is None and sig[32] is None and sig[33] is not None   # 26 + 9 - 2 = índice 33
    assert hist[33] == pytest.approx(line[33] - sig[33])


def test_indicators_are_causal():
    base = [100 + (i % 9) * 1.5 + i * 0.2 for i in range(90)]
    _, _, full_hist = macd(base)
    _, _, cut_hist = macd(base[:60])
    for a, b in zip(full_hist[:60], cut_hist):
        assert (a is None and b is None) or a == pytest.approx(b)
    for a, b in zip(rsi(base)[:60], rsi(base[:60])):
        assert (a is None and b is None) or a == pytest.approx(b)
