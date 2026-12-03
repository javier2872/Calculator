from datetime import date

import pytest

from ibex_data import storage
from ibex_data.cli import collect


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def row(d, close=10.0, volume=1000, adj=None):
    return {
        "date": d,
        "open": close,
        "high": close + 1,
        "low": close - 1,
        "close": close,
        "adj_close": adj if adj is not None else close,
        "volume": volume,
    }


def test_init_creates_tables(conn):
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"instruments", "index_membership", "prices_daily", "fetch_log", "quality_issues"} <= names


def test_upsert_prices_is_idempotent_and_updates(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [row("2026-01-02", 10.0)], "ibkr")
    storage.upsert_prices(conn, iid, [row("2026-01-02", 10.5, adj=9.9)], "ibkr")
    rows = conn.execute("SELECT close, adj_close FROM prices_daily").fetchall()
    assert len(rows) == 1
    assert rows[0]["close"] == 10.5 and rows[0]["adj_close"] == 9.9


def test_same_date_from_two_sources_is_kept(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [row(date(2026, 1, 2))], "ibkr")
    storage.upsert_prices(conn, iid, [row(date(2026, 1, 2))], "csv")
    assert conn.execute("SELECT COUNT(*) FROM prices_daily").fetchone()[0] == 2


def test_last_date(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    assert storage.last_date(conn, iid, "ibkr") is None
    storage.upsert_prices(conn, iid, [row("2026-01-02"), row("2026-01-05")], "ibkr")
    assert storage.last_date(conn, iid, "ibkr") == "2026-01-05"


def test_load_universe_csv(conn, tmp_path):
    p = tmp_path / "u.csv"
    p.write_text(
        "ticker,ib_symbol,name,isin,exchange,currency\nSAN,SAN,Santander,,BME,EUR\nBBVA,,BBVA,,,\n,,,,,\n",
        encoding="utf-8",
    )
    assert storage.load_universe_csv(conn, p, as_of="2026-11-29") == 2
    r = conn.execute("SELECT ib_symbol, currency FROM instruments WHERE ticker='BBVA'").fetchone()
    assert r["ib_symbol"] == "BBVA" and r["currency"] == "EUR"
    assert conn.execute("SELECT COUNT(*) FROM index_membership").fetchone()[0] == 2


class FakeSource:
    name = "fake"
    volume_scope = "primary"

    def __init__(self, fail_for=None):
        self.fail_for = fail_for
        self.calls = []

    def fetch_daily(self, symbol, start, end):
        self.calls.append((symbol, start, end))
        if symbol == self.fail_for:
            raise RuntimeError("sin datos")
        return [row(end.isoformat())]


def test_collect_continues_after_error_and_logs(conn):
    storage.upsert_instrument(conn, "SAN", ib_symbol="SAN")
    storage.upsert_instrument(conn, "BBVA", ib_symbol="BBVA")
    summary = collect(conn, FakeSource(fail_for="SAN"), years=1)
    assert summary["ok"] == 1 and summary["error"] == 1
    statuses = {r["status"] for r in conn.execute("SELECT status FROM fetch_log")}
    assert statuses == {"ok", "error"}
    assert conn.execute("SELECT volume_scope FROM prices_daily").fetchone()[0] == "primary"


def test_incremental_uses_overlap(conn):
    iid = storage.upsert_instrument(conn, "SAN", ib_symbol="SAN")
    storage.upsert_prices(conn, iid, [row("2026-06-01")], "fake")
    src = FakeSource()
    collect(conn, src, years=10, incremental=True)
    start = src.calls[0][1]
    assert start == date(2026, 6, 1).replace(month=5, day=2)  # 30 días antes
