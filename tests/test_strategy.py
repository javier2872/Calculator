from ibex_data import config
from ibex_data.strategies import macd_rsi as strategy

P = config.STRATEGY_A["params"]
D = [f"2026-01-{i:02d}" for i in range(1, 8)]


def signals(hist, rsi_values):
    return [(s["date"], s["signal"]) for s in strategy.generate(D[:len(hist)], hist, rsi_values, P)]


def test_buy_on_cross_up_with_rsi_below_limit():
    assert signals([-1, 1], [None, 50]) == [("2026-01-02", "buy")]


def test_no_buy_when_rsi_overbought_or_missing():
    assert signals([-1, 1], [None, 70]) == []        # 70 no es < 70
    assert signals([-1, 1], [None, 85]) == []
    assert signals([-1, 1], [None, None]) == []


def test_sell_on_cross_down_regardless_of_rsi():
    assert signals([1, -1], [None, 90]) == [("2026-01-02", "sell")]
    assert signals([1, -1], [None, 10]) == [("2026-01-02", "sell")]


def test_holds_when_no_cross_or_not_enough_data():
    assert signals([1, 2, 3], [50, 50, 50]) == []
    assert signals([-1, -2, -3], [50, 50, 50]) == []
    assert signals([None, -1, 1], [None, 50, 50]) == [("2026-01-03", "buy")]
    assert signals([None, 1], [None, 50]) == []


def test_zero_histogram_counts_as_before_cross():
    assert signals([0, 1], [None, 40]) == [("2026-01-02", "buy")]
    assert signals([0, -1], [None, 40]) == [("2026-01-02", "sell")]


def test_rsi_flag_is_information_only():
    assert strategy.rsi_flag(75) == "sobrecompra" and strategy.rsi_flag(25) == "sobreventa"
    assert strategy.rsi_flag(50) is None and strategy.rsi_flag(None) is None
