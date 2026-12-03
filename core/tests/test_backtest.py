import math
import random

import pytest

from trading_core.backtest import deflated_sharpe, stats, window_return


def test_stats_basic():
    s = stats([0.01, -0.02, 0.01])
    assert s["mdd"] == pytest.approx(-0.02)
    assert s["total"] == pytest.approx(1.01 * 0.98 * 1.01 - 1)
    assert stats([0.01])["sharpe"] is None


def test_window_return_uses_inclusive_dates():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    assert window_return(dates, [0.1, 0.1, 0.1], "2020-01-02", "2020-01-03") == pytest.approx(1.1 * 1.1 - 1)


def test_deflated_sharpe_penalises_many_trials():
    rnd = random.Random(1)
    rets = [0.001 + rnd.gauss(0, 0.01) for _ in range(2000)]
    few = deflated_sharpe(rets, [0.0, 0.01])
    many = deflated_sharpe(rets, [rnd.gauss(0, 0.03) for _ in range(200)])
    assert 0 <= many < few <= 1


def test_deflated_sharpe_needs_data():
    with pytest.raises(ValueError):
        deflated_sharpe([0.1, 0.2], [0.1, 0.2])
    assert math.isfinite(deflated_sharpe([0.01, -0.01, 0.02, 0.0], [0.1, -0.1, 0.05]))
