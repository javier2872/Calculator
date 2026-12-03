import pytest

from forex_data import config
from forex_data.market import known_by_date, load_market


def test_currency_values_and_crosses(filled):
    m = load_market(filled)
    assert m.anchor == "USD" and m.currencies == ["EUR", "GBP", "JPY", "USD"]
    t = 100
    assert m.value["EUR"][t] == pytest.approx(m.close["EURUSD"][t])
    assert m.value["JPY"][t] == pytest.approx(1 / m.close["USDJPY"][t])
    eurjpy = m.cross("EUR", "JPY")[t]
    assert eurjpy == pytest.approx(m.close["EURUSD"][t] * m.close["USDJPY"][t])


def test_monthly_data_used_only_after_publication():
    dates = ["2020-01-15", "2020-02-15", "2020-03-02", "2020-04-01"]
    obs = [("2020-01-01", 1.0), ("2020-02-01", 2.0), ("2020-03-01", 3.0)]
    known = known_by_date(dates, obs)
    assert config.MONTHLY_LAG_MONTHS == 2
    assert known == [None, None, 1.0, 2.0]


def test_daily_data_known_next_day():
    assert known_by_date(["2020-01-01", "2020-01-02"], [("2020-01-01", 5.0), ("2020-01-02", 6.0)]) == [None, 5.0]


def test_rates_and_missing_series(filled):
    m = load_market(filled)
    assert any(x is not None for x in m.rate["USD"]) and all(x is None for x in m.rate["GBP"])
    assert m.cost["GBPUSD"] == config.DEFAULT_COST_BP / 10000
