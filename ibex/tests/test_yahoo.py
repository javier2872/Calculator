"""Tests de la fuente Yahoo. Las respuestas de `tests/fixtures` son descargas reales de Yahoo Finance."""

import copy
import json
from datetime import date
from pathlib import Path

import pytest

from ibex_data import config, quality, storage
from ibex_data.cli import collect
from ibex_data.sources import YahooSource, parse_yahoo_chart

FIXTURES = Path(__file__).parent / "fixtures"


def real(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def test_parse_real_ntgy_response_contains_the_session_ib_misses():
    rows = {r["date"]: r for r in parse_yahoo_chart(real("yahoo_ntgy_2021-09.json"))}
    assert sorted(rows)[0] == date(2021, 9, 10) and sorted(rows)[-1] == date(2021, 9, 17)
    r = rows[date(2021, 9, 14)]
    assert r["close"] == pytest.approx(21.84, abs=1e-6) and r["volume"] == 1468663
    assert r["adj_close"] == pytest.approx(15.937, abs=1e-3)


def test_parse_real_rovi_response_has_zero_volume_placeholder():
    rows = {r["date"]: r for r in parse_yahoo_chart(real("yahoo_rovi_2018-09.json"))}
    assert rows[date(2018, 9, 5)]["volume"] == 0
    assert rows[date(2018, 9, 5)]["close"] == rows[date(2018, 9, 4)]["close"]


def test_parse_skips_days_with_null_values():
    payload = copy.deepcopy(real("yahoo_ntgy_2021-09.json"))
    payload["chart"]["result"][0]["indicators"]["quote"][0]["close"][2] = None
    dates = [r["date"] for r in parse_yahoo_chart(payload)]
    assert date(2021, 9, 14) not in dates and len(dates) == 5


def test_parse_handles_empty_and_error_payloads():
    assert parse_yahoo_chart({"chart": {"result": None, "error": None}}) == []
    payload = copy.deepcopy(real("yahoo_ntgy_2021-09.json"))
    payload["chart"]["result"][0]["timestamp"] = []
    assert parse_yahoo_chart(payload) == []
    with pytest.raises(LookupError, match="No data found"):
        parse_yahoo_chart({"chart": {"result": None, "error": {"description": "No data found"}}})


def test_yahoo_symbol_mapping(monkeypatch):
    assert config.yahoo_symbol("SAN") == "SAN.MC"
    monkeypatch.setitem(config.YAHOO_SYMBOL_OVERRIDES, "MTS", "MT.AS")
    assert config.yahoo_symbol("MTS") == "MT.AS"


def test_collect_with_yahoo_uses_yahoo_symbols_and_source_name(conn):
    storage.upsert_instrument(conn, "NTGY", ib_symbol="NTGY")
    seen = []

    def fake_http(url):
        seen.append(url)
        return real("yahoo_ntgy_2021-09.json")

    src = YahooSource(fetch_json=fake_http, pause_seconds=0)
    summary = collect(conn, src, years=10, symbol_for=lambda i: config.yahoo_symbol(i["ticker"]))
    assert summary["ok"] == 1 and "NTGY.MC" in seen[0]
    assert {r["source"] for r in conn.execute("SELECT source FROM prices_daily")} == {"yahoo"}
    assert conn.execute("SELECT volume FROM prices_daily WHERE date='2021-09-14'").fetchone()["volume"] == 1468663


def test_yahoo_error_does_not_stop_the_rest(conn):
    storage.upsert_instrument(conn, "BAD")
    storage.upsert_instrument(conn, "NTGY")

    def fake_http(url):
        if "BAD" in url:
            raise OSError("429")
        return real("yahoo_ntgy_2021-09.json")

    summary = collect(
        conn,
        YahooSource(fetch_json=fake_http, pause_seconds=0),
        years=10,
        symbol_for=lambda i: config.yahoo_symbol(i["ticker"]),
    )
    assert summary["ok"] == 1 and summary["error"] == 1


def test_compare_sources_arithmetic(conn):
    """Prueba de la aritmética de la comparación con cifras elegidas a mano (no es una descarga)."""
    iid = storage.upsert_instrument(conn, "SAN")

    def d(day, c, v):
        return {"date": day, "open": c, "high": c, "low": c, "close": c, "adj_close": c, "volume": v}

    storage.upsert_prices(conn, iid, [d("2026-01-05", 10.0, 1000), d("2026-01-06", 10.0, 3000)], "ibkr")
    storage.upsert_prices(conn, iid, [d("2026-01-05", 10.1, 2000), d("2026-01-06", 10.0, 6000)], "yahoo")
    [row] = quality.compare_sources(conn, "SAN")
    assert row["common_sessions"] == 2 and row["median_volume_ratio"] == pytest.approx(0.5)
    assert row["median_close_diff"] == pytest.approx((0.1 / 10.1) / 2, rel=1e-6)
