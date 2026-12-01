from datetime import date

import pytest

from ibex_data import storage
from ibex_data.cli import collect_macro
from ibex_data.sources import load_macro_csv, parse_fred_csv


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def test_parse_fred_csv_skips_missing_and_accepts_both_headers():
    text = "observation_date,ECBDFR\n2026-01-01,2.00\n2026-01-02,.\n2026-01-03,2.25\n"
    assert parse_fred_csv(text) == [(date(2026, 1, 1), 2.0), (date(2026, 1, 3), 2.25)]
    assert parse_fred_csv("DATE,DFF\n2026-01-01,4.5\n") == [(date(2026, 1, 1), 4.5)]


def test_series_csv_and_observations_idempotent(conn, tmp_path):
    f = tmp_path / "s.csv"
    f.write_text("code,name,currency,frequency,provider,provider_id\nECB_DFR,BCE,EUR,daily,fred,ECBDFR\n")
    assert storage.load_macro_series_csv(conn, f) == 1
    sid = conn.execute("SELECT id FROM macro_series").fetchone()["id"]
    storage.upsert_macro_obs(conn, sid, [("2026-01-01", 2.0), ("2026-01-02", None)], "fred")
    storage.upsert_macro_obs(conn, sid, [("2026-01-01", 2.1)], "fred")
    rows = conn.execute("SELECT value FROM macro_observations").fetchall()
    assert [r["value"] for r in rows] == [2.1]


def test_collect_macro_continues_after_error(conn):
    storage.upsert_macro_series(conn, "A", provider="fred", provider_id="BAD")
    storage.upsert_macro_series(conn, "B", provider="fred", provider_id="OK")
    storage.upsert_macro_series(conn, "C", provider="csv")  # no se toca

    def fetcher(pid):
        if pid == "BAD":
            raise OSError("sin red")
        return [(date(2026, 1, 1), 1.0)]

    summary = collect_macro(conn, fetcher)
    assert summary["ok"] == 1 and summary["error"] == 1 and summary["rows"] == 1


def test_meetings_and_next(conn, tmp_path):
    f = tmp_path / "m.csv"
    f.write_text("bank,meeting_date\necb,2026-12-17\nECB,2027-02-05\nFED,2026-12-16\nFED,2026-10-01\n")
    assert storage.load_cb_meetings_csv(conn, f) == 4
    storage.load_cb_meetings_csv(conn, f)  # idempotente
    nxt = {r["bank"]: r["meeting_date"] for r in storage.next_meetings(conn, "2026-11-29")}
    assert nxt == {"ECB": "2026-12-17", "FED": "2026-12-16"}


def test_load_macro_csv(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("date,value\n2026-01-01,0.25\n2026-02-01,\n")
    assert load_macro_csv(f) == [(date(2026, 1, 1), 0.25)]
