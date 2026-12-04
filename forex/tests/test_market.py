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


def test_stale_series_stops_being_used():
    """Una serie mensual que deja de publicarse se usa hasta `max_stale_months` después de su último dato."""
    obs = [("2025-01-01", 1.0), ("2025-02-01", 2.0), ("2025-03-01", 3.0)]  # última: marzo, publicada en mayo
    dates = ["2025-05-02", "2025-11-28", "2025-12-01", "2026-03-02"]
    assert known_by_date(dates, obs) == [3.0, 3.0, 3.0, 3.0]
    assert known_by_date(dates, obs, max_stale_months=6) == [3.0, 3.0, None, None]


def test_regular_monthly_series_never_expires():
    obs = [(f"2024-{m:02d}-01", float(m)) for m in range(1, 13)]
    dates = ["2024-06-03", "2024-12-02", "2025-02-03"]
    assert known_by_date(dates, obs, max_stale_months=6) == [4.0, 10.0, 12.0]
