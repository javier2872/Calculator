import pytest

from ibex_data import quality
from ibex_data import storage
from ibex_data.cli import collect_fx


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def bar(d, close=1.10):
    return {"date": d, "open": close, "high": close + 0.01, "low": close - 0.01, "close": close}


class FakeFx:
    name = "fake_fx"
    volume_scope = "none"

    def __init__(self, fail=()):
        self.fail = set(fail)

    def fetch_daily(self, pair, start, end):
        if pair in self.fail:
            raise LookupError("sin permiso")
        return [bar("2026-01-05"), bar("2026-01-06", 1.11)]


def test_load_pairs_csv(conn, tmp_path):
    f = tmp_path / "p.csv"
    f.write_text("pair,base,quote,ib_symbol\nEURUSD,EUR,USD,EUR\nEURCNH,EUR,CNH,EUR\n")
    assert storage.load_fx_pairs_csv(conn, f) == 2
    assert storage.load_fx_pairs_csv(conn, f) == 2  # idempotente
    assert conn.execute("SELECT COUNT(*) c FROM fx_pairs").fetchone()["c"] == 2


def test_upsert_fx_idempotent_and_last_date(conn):
    pid = storage.upsert_fx_pair(conn, "EURUSD", "EUR", "USD")
    storage.upsert_fx(conn, pid, [bar("2026-01-05", 1.10)], "s")
    storage.upsert_fx(conn, pid, [bar("2026-01-05", 1.12), bar("2026-01-06")], "s")
    assert conn.execute("SELECT COUNT(*) c FROM fx_daily").fetchone()["c"] == 2
    assert conn.execute("SELECT close FROM fx_daily WHERE date='2026-01-05'").fetchone()["close"] == 1.12
    assert storage.last_fx_date(conn, pid, "s") == "2026-01-06"
    assert storage.last_fx_date(conn, pid, "otra") is None


def test_collect_fx_continues_after_error(conn):
    storage.upsert_fx_pair(conn, "EURCNH", "EUR", "CNH")
    storage.upsert_fx_pair(conn, "EURUSD", "EUR", "USD")
    summary = collect_fx(conn, FakeFx(fail={"EURCNH"}), years=1)
    assert summary["ok"] == 1 and summary["error"] == 1
    statuses = {r["status"] for r in conn.execute("SELECT status FROM fx_fetch_log")}
    assert statuses == {"ok", "error"}


def test_fx_quality_flags_jump_and_bad_ohlc_once(conn):
    pid = storage.upsert_fx_pair(conn, "EURUSD", "EUR", "USD")
    bad = {"date": "2026-01-07", "open": 1.1, "high": 1.0, "low": 1.2, "close": 1.1}
    storage.upsert_fx(conn, pid, [bar("2026-01-05", 1.10), bar("2026-01-06", 1.30), bad], "s")
    checks = {i.check for i in quality.run_fx_checks(conn)}
    assert "big_jump" in checks and "ohlc_inconsistent" in checks
    quality.run_fx_checks(conn)
    n = conn.execute("SELECT COUNT(*) c FROM fx_quality_issues").fetchone()["c"]
    assert n == len(quality.run_fx_checks(conn))
