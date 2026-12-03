import math
from datetime import date, timedelta

import pytest

from ibex_data import storage
from ibex_data.strategies import momentum as portfolio
from trading_core.backtest import stats

P = {
    "lookback": 252,
    "skip": 21,
    "top_n": 2,
    "market_sma": 200,
    "vol_target": 0.15,
    "vol_window": 60,
    "max_exposure": 1.0,
}


def sessions(n, start=date(2020, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def market(paths, n=None):
    """paths: {ticker: lista de rentabilidades diarias}. Construye un Market sin base de datos."""
    n = n or len(next(iter(paths.values())))
    dates = sessions(n + 1)
    tickers = list(paths)
    close = []
    for t in tickers:
        c = [100.0]
        for r in paths[t]:
            c.append(c[-1] * (1 + r))
        close.append(c)
    m = portfolio.Market(dates, tickers, list(range(1, len(tickers) + 1)), close, [0] * len(tickers))
    m.ret = [[0.0] + [c[t] / c[t - 1] - 1 for t in range(1, len(c))] for c in close]
    return m


def steady(n, daily):
    return [daily] * n


def test_selects_best_12_1_momentum_and_ignores_last_month():
    n = 300
    # C sube mucho en el último mes pero nada antes: no debe contar
    paths = {"A": steady(n, 0.002), "B": steady(n, 0.001), "C": [0.0] * (n - 21) + [0.02] * 21, "D": steady(n, -0.001)}
    m = market(paths)
    t = len(m.dates) - 2
    ranks = sorted(portfolio.momentum_12_1(m, t, 252, 21).items(), key=lambda x: -x[1])
    assert [m.tickers[k] for k, _ in ranks[:2]] == ["A", "B"]


def test_no_momentum_without_one_year_of_history():
    m = market({"A": steady(300, 0.001)})
    m.first = [100]
    assert portfolio.momentum_12_1(m, 300, 252, 21) == {}


def test_filter_goes_to_cash_when_index_below_its_average():
    n = 320
    falling = [0.001] * 250 + [-0.004] * (n - 250)  # el índice cae al final
    m = market({"A": falling, "B": [x * 0.5 for x in falling], "C": falling})
    res = portfolio.run(m, P, cost=0.0)
    last_me = max(res.targets)
    assert res.filter_on[res.dates.index(last_me)] == 0
    assert res.weights[res.dates.index(last_me)] == {}


def test_invests_when_index_above_average():
    n = 320
    m = market({"A": steady(n, 0.002), "B": steady(n, 0.001), "C": steady(n, 0.0005)})
    res = portfolio.run(m, P, cost=0.0)
    last_me = max(res.targets)
    t = res.dates.index(last_me)
    assert res.filter_on[t] == 1
    assert {m.tickers[k] for k in res.weights[t]} == {"A", "B"}


def test_volatility_control_reduces_exposure_and_never_exceeds_one():
    n = 400
    calm = [0.001 + (0.002 if i % 2 else -0.002) for i in range(n)]  # ~3 % anual de volatilidad
    wild = [0.001 + (0.04 if i % 2 else -0.04) for i in range(n)]  # ~63 % anual
    for path, expect_low in ((calm, False), (wild, True)):
        m = market({"A": path, "B": path, "C": [0.0] * n})
        res = portfolio.run(m, P, cost=0.0)
        assert all(0 <= s <= 1.0 for s in res.scale)
        if expect_low:
            assert res.scale[-1] < 0.5
        else:
            assert res.scale[-1] == 1.0


def test_no_lookahead_weights_apply_two_sessions_later():
    m = market({"A": steady(10, 0.01)})
    weights = [{} for _ in m.dates]
    weights[3] = {0: 1.0}
    rets, expo = portfolio.portfolio_returns(m, weights, cost=0.0)
    assert expo[4] == 0 and expo[5] == 1.0  # decidido al cierre de 3, se opera al cierre de 4
    assert rets[4] == 0 and rets[5] == pytest.approx(0.01)


def test_costs_charged_on_buy_and_sell():
    m = market({"A": [0.0] * 10})
    weights = [{} for _ in m.dates]
    weights[2] = {0: 1.0}
    weights[3] = {}
    rets, _ = portfolio.portfolio_returns(m, weights, cost=0.001)
    assert rets[4] == pytest.approx(-0.001) and rets[5] == pytest.approx(-0.001)


def test_stats_and_save_roundtrip():
    s = stats([0.01, -0.02, 0.01])
    assert s["mdd"] == pytest.approx(-0.02)
    c = storage.connect(":memory:")
    storage.init_db(c)
    for t in ("A", "B", "C"):
        storage.upsert_instrument(c, t)
    n = 320
    m = market({"A": steady(n, 0.002), "B": steady(n, 0.001), "C": steady(n, 0.0005)})
    res = portfolio.run(m, P, cost=0.001)
    out = portfolio.save(c, res, "momentum_filtro_vol", "1.0")
    assert out["days"] == len(m.dates)
    expected = sum(len(sel) for sel in res.targets.values())
    assert expected > 0
    assert c.execute("SELECT COUNT(*) FROM portfolio_targets").fetchone()[0] == expected
    nav = c.execute("SELECT nav FROM portfolio_daily ORDER BY date DESC LIMIT 1").fetchone()[0]
    assert nav == pytest.approx(math.prod(1 + r for r in res.ret))
