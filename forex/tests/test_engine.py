import pytest

from forex_data.market import load_market
from forex_data.strategies.engine import pair_returns, simulate, vol_scale


def test_weights_apply_two_sessions_later_with_costs():
    rets = {"A": [0.0, 0.0, 0.0, 0.01, 0.01, 0.01]}
    w = {"A": [0.0, 1.0, 1.0, 1.0, 1.0, 1.0]}
    r, g = simulate(w, rets, {"A": 0.001})
    assert g[:3] == [0.0, 0.0, 0.0] and g[3] == 1.0
    assert r[3] == pytest.approx(0.01 - 0.001) and r[4] == pytest.approx(0.01)


def test_short_position_earns_when_price_falls():
    r, _ = simulate({"A": [-1.0] * 4}, {"A": [0.0, 0.0, -0.02, -0.02]}, {"A": 0.0})
    assert r[2] == pytest.approx(0.02)


def test_carry_added_to_pair_returns(filled):
    m = load_market(filled)
    spot = pair_returns(m, with_carry=False)["EURUSD"]
    carry = pair_returns(m, with_carry=True)["EURUSD"]
    t = len(m.dates) - 1
    expected = (m.rate["EUR"][t - 1] - m.rate["USD"][t - 1]) / 100 / 252
    assert carry[t] - spot[t] == pytest.approx(expected)
    assert expected < 0  # EUR rinde menos que USD en los datos de prueba


def test_vol_scale_capped():
    calm = [0.0001 * (1 if i % 2 else -1) for i in range(200)]
    s = vol_scale(calm, target=0.10, window=60, max_leverage=3.0)
    assert max(s) == 3.0 and all(x > 0 for x in s)
