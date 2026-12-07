from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from trading_core.sources import IBKRFxSource, IBKRSource, adjusted_duration

TODAY = date(2026, 12, 1)


def test_adjusted_duration():
    assert adjusted_duration(TODAY - timedelta(days=30), TODAY) == "35 D"
    assert adjusted_duration(TODAY - timedelta(days=int(365.25 * 10)), TODAY) == "11 Y"
    assert adjusted_duration(TODAY - timedelta(days=360), TODAY) == "365 D"


class FakeIB:
    """Simula IB: ADJUSTED_LAST solo acepta fecha final vacía; 10+ años no responde."""

    def __init__(self, fail_long=False):
        self.calls = []
        self.fail_long = fail_long

    def reqHistoricalData(self, contract, endDateTime, durationStr, barSizeSetting, whatToShow, useRTH, formatDate):
        self.calls.append((whatToShow, endDateTime, durationStr))
        if whatToShow == "ADJUSTED_LAST":
            assert endDateTime == "", "IB rechaza fecha final con ADJUSTED_LAST"
            if self.fail_long and durationStr != "1 Y":
                return []
        d = date.today() - timedelta(days=1)
        return [SimpleNamespace(date=d, open=10, high=11, low=9, close=10, volume=100)]


def make_source(ib):
    src = IBKRSource("h", 1, 1, "BM", pacing_seconds=0, chunk_years=1)
    src.ib = ib
    src._contract = lambda symbol: object()
    return src


def test_adjusted_requested_once_with_empty_end_date():
    ib = FakeIB()
    rows = make_source(ib).fetch_daily("SAN", date.today() - timedelta(days=30), date.today())
    adj_calls = [c for c in ib.calls if c[0] == "ADJUSTED_LAST"]
    assert len(adj_calls) == 1 and adj_calls[0][1] == ""
    assert rows and rows[0]["adj_close"] == 10


def test_adjusted_falls_back_to_one_year():
    ib = FakeIB(fail_long=True)
    rows = make_source(ib).fetch_daily("SAN", date.today() - timedelta(days=3650), date.today())
    adj_durations = [c[2] for c in ib.calls if c[0] == "ADJUSTED_LAST"]
    assert adj_durations[-1] == "1 Y" and len(adj_durations) == 2
    assert rows


def test_unknown_contract_gives_clear_error():
    import pytest

    class NoneIB(FakeIB):
        def qualifyContracts(self, c):
            return [None]  # lo que devuelve ib_async cuando IB no conoce el contrato

    src = IBKRSource("h", 1, 1, "BM", pacing_seconds=0)
    src.ib = NoneIB()
    with pytest.raises(LookupError, match="find-symbol"):
        src._contract("XXX")


def test_symbol_with_exchange_override():
    src = IBKRSource("h", 1, 1, "BM", pacing_seconds=0)
    assert src._split_symbol("MT@AEB") == ("MT", "AEB")
    assert src._split_symbol("SAN") == ("SAN", "BM")
    assert src._split_symbol("MT@") == ("MT", "BM")


def test_contract_uses_exchange_override():
    seen = []

    class SpyIB(FakeIB):
        def qualifyContracts(self, c):
            seen.append((c.symbol, c.primaryExchange))
            return [c]

    src = IBKRSource("h", 1, 1, "BM", pacing_seconds=0)
    src.ib = SpyIB()
    src._contract("MT@AEB")
    src._contract("SAN")
    assert seen == [("MT", "AEB"), ("SAN", "BM")]


def test_fx_prices_from_decimal_become_float():
    """IB puede devolver precios Decimal; SQLite solo acepta float."""

    class DecimalIB:
        def reqHistoricalData(self, contract, **kwargs):
            d = date(2026, 11, 30)
            p = Decimal("1.05")
            return [SimpleNamespace(date=d, open=p, high=p, low=p, close=p)]

    src = IBKRFxSource("h", 1, 1, "BM", pacing_seconds=0, chunk_years=1)
    src.ib = DecimalIB()
    src._contract = lambda pair: object()
    rows = src.fetch_daily("EURUSD", date(2026, 11, 1), date(2026, 12, 1))
    assert len(rows) == 1
    assert all(type(rows[0][k]) is float for k in ("open", "high", "low", "close"))


class HourlyIB:
    """Simula IB para velas de 1 hora: MIDPOINT y BID_ASK, en tramos que terminan en endDateTime."""

    def __init__(self):
        self.calls = []

    def reqHistoricalData(self, contract, endDateTime, durationStr, barSizeSetting, whatToShow, useRTH, formatDate):
        self.calls.append((whatToShow, endDateTime, durationStr, barSizeSetting, formatDate))
        days = int(durationStr.split()[0])
        out = []
        for h in range(days * 24):
            ts = endDateTime - timedelta(hours=h + 1)
            if whatToShow == "MIDPOINT":
                p = Decimal("1.1")
                out.append(SimpleNamespace(date=ts, open=p, high=p, low=p, close=p))
            else:
                out.append(SimpleNamespace(date=ts, open=Decimal("1.09995"), high=0, low=0, close=Decimal("1.10005")))
        return out


def test_fx_hourly_bars_with_spread_in_utc():
    src = IBKRFxSource("h", 1, 1, "BM", pacing_seconds=0)
    ib = HourlyIB()
    src.ib = ib
    src._contract = lambda pair: object()
    end = datetime(2026, 12, 4, 21, 0)
    rows = src.fetch_hourly("EURUSD", end - timedelta(days=50), end, chunk_days=30)
    assert {c[0] for c in ib.calls} == {"MIDPOINT", "BID_ASK"}
    assert all(c[2] == "30 D" and c[3] == "1 hour" and c[4] == 2 for c in ib.calls)
    assert all(c[1].tzinfo is timezone.utc for c in ib.calls)
    assert len(ib.calls) == 4  # 50 días en tramos de 30: dos tramos, cada uno con MIDPOINT y BID_ASK
    tss = [r["ts"] for r in rows]
    assert tss == sorted(set(tss)) and tss[0] == "2026-10-15T21:00" and tss[-1] == "2026-12-04T20:00"
    assert len(rows) == 50 * 24
    r = rows[-1]
    assert type(r["close"]) is float and abs(r["spread"] - 0.0001) < 1e-9


def test_utc_hour_conversions():

    from trading_core.sources.ibkr import _utc_hour

    madrid = timezone(timedelta(hours=1))
    assert _utc_hour(datetime(2026, 12, 4, 10, 0, tzinfo=madrid)) == datetime(2026, 12, 4, 9, 0)
    assert _utc_hour(datetime(2026, 12, 4, 9, 0)) == datetime(2026, 12, 4, 9, 0)
    assert _utc_hour("1764838800") == datetime(2025, 12, 4, 9, 0)
    assert _utc_hour(date(2026, 12, 4)) is None


def test_usd_stocks_only_adjusted_series():
    """S&P 500: moneda USD y solo ADJUSTED_LAST (una petición por valor)."""
    ib = FakeIB()
    src = IBKRSource("h", 1, 1, "", pacing_seconds=0, currency="USD", adjusted_only=True)
    src.ib = ib
    src._contract = lambda symbol: object()
    rows = src.fetch_daily("AAPL", date.today() - timedelta(days=30), date.today())
    assert [c[0] for c in ib.calls] == ["ADJUSTED_LAST"]
    assert len(rows) == 1 and rows[0]["adj_close"] == 10 and rows[0]["close"] is None
    assert type(rows[0]["adj_close"]) is float


def test_contract_uses_currency_and_smart_without_primary_exchange(monkeypatch):
    import sys
    import types

    made = []

    class Stock:
        def __init__(self, symbol, exchange, currency, **kw):
            made.append((symbol, exchange, currency, kw))

    monkeypatch.setitem(sys.modules, "ib_async", types.SimpleNamespace(Stock=Stock))

    class QualIB(FakeIB):
        def qualifyContracts(self, c):
            return [c]

    src = IBKRSource("h", 1, 1, "", pacing_seconds=0, currency="USD")
    src.ib = QualIB()
    src._contract("BRK B")
    assert made[-1] == ("BRK B", "SMART", "USD", {})
    src._contract("AAPL@NASDAQ")
    assert made[-1] == ("AAPL", "SMART", "USD", {"primaryExchange": "NASDAQ"})
