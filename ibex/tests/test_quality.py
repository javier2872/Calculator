import pytest

from ibex_data import quality, storage


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def bar(d, o=10, h=11, l=9, c=10, adj=None, v=1000):
    return {"date": d, "open": o, "high": h, "low": l, "close": c, "adj_close": c if adj is None else adj, "volume": v}


def checks(conn, **kw):
    return {(i.check, i.date) for i in quality.run_checks(conn, use_calendar=False, **kw)}


def test_clean_data_has_no_issues(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [bar("2026-01-05"), bar("2026-01-06"), bar("2026-01-07")], "ibkr")
    assert checks(conn) == set()


def test_detects_ohlc_problems(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(
        conn,
        iid,
        [
            bar("2026-01-05"),
            bar("2026-01-06", h=8),  # máximo menor que el cierre
            bar("2026-01-07", c=-1, o=-1, h=-1, l=-1),
        ],
        "ibkr",
    )
    found = checks(conn)
    assert ("ohlc_inconsistent", "2026-01-06") in found
    assert ("ohlc_invalid", "2026-01-07") in found


def test_detects_big_jump_when_both_closes_move(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(
        conn,
        iid,
        [
            bar("2026-01-05"),
            bar("2026-01-06", c=20, h=21, adj=20, o=15),
            bar("2026-01-07", c=20, adj=20, o=20, h=21, l=19),
        ],
        "ibkr",
    )
    assert ("big_jump", "2026-01-06") in checks(conn, max_abs_return=0.25)


def test_adjusted_only_jump_is_an_adjustment_artifact(conn):
    iid = storage.upsert_instrument(conn, "IAG")
    # el cierre sin ajustar casi no se mueve, pero el ajustado salta un 100 %
    storage.upsert_prices(
        conn,
        iid,
        [
            bar("2026-01-05", c=10, adj=5),
            bar("2026-01-06", c=10.5, h=11, adj=10.5),
            bar("2026-01-07", c=10.5, adj=10.5),
        ],
        "ibkr",
    )
    found = checks(conn, max_abs_return=0.25)
    assert ("adjustment_artifact", "2026-01-06") in found
    assert not any(c == "big_jump" for c, _ in found)


def test_split_is_not_a_jump_when_adjusted(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    # el cierre sin ajustar cae a la mitad, pero el ajustado es continuo
    storage.upsert_prices(
        conn,
        iid,
        [
            bar("2026-01-05", c=20, adj=10, h=21, o=20, l=19),
            bar("2026-01-06", c=10, adj=10),
        ],
        "ibkr",
    )
    assert not any(c == "big_jump" for c, _ in checks(conn))


def test_detects_zero_volume_and_gap(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(
        conn,
        iid,
        [
            bar("2026-01-05", v=0),
            bar("2026-02-02"),  # casi un mes sin datos
        ],
        "ibkr",
    )
    found = checks(conn, max_gap_business_days=5)
    assert ("zero_volume", "2026-01-05") in found
    assert ("gap", "2026-02-02") in found


def test_detects_source_mismatch(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [bar("2026-01-05", c=10)], "ibkr")
    storage.upsert_prices(conn, iid, [bar("2026-01-05", c=10.5, h=11, o=10.2)], "otra")
    assert ("source_mismatch", "2026-01-05") in checks(conn, tolerance=0.005)


def test_issues_are_persisted_once(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [bar("2026-01-05", v=0)], "ibkr")
    quality.run_checks(conn, use_calendar=False)
    quality.run_checks(conn, use_calendar=False)
    assert conn.execute("SELECT COUNT(*) FROM quality_issues").fetchone()[0] == 1


def _issue(conn, ticker="SAN", d="2026-01-05"):
    iid = storage.upsert_instrument(conn, ticker)
    storage.upsert_prices(conn, iid, [bar(d, v=0)], "ibkr")
    quality.run_checks(conn, use_calendar=False)
    return iid


def test_review_issue_marks_status_and_note(conn):
    _issue(conn)
    assert storage.review_issue(conn, "SAN", "2026-01-05", "ignored", "poca negociación") == 1
    row = conn.execute("SELECT status, note, reviewed_at FROM quality_issues").fetchone()
    assert row["status"] == "ignored" and row["note"] == "poca negociación" and row["reviewed_at"]
    assert storage.open_issues(conn) == []
    assert storage.issue_counts(conn) == {"ignored": 1}


def test_review_issue_rejects_unknown_status_and_missing_issue(conn):
    _issue(conn)
    with pytest.raises(ValueError):
        storage.review_issue(conn, "SAN", "2026-01-05", "inventado")
    assert storage.review_issue(conn, "SAN", "2030-01-01", "ignored") == 0
    assert storage.review_issue(conn, "XXX", "2026-01-05", "ignored") == 0


def test_review_survives_rerun_and_stale_open_issues_are_removed(conn):
    iid = _issue(conn)
    storage.review_issue(conn, "SAN", "2026-01-05", "real_event", check="zero_volume")
    quality.run_checks(conn, use_calendar=False)
    assert conn.execute("SELECT status FROM quality_issues").fetchone()["status"] == "real_event"
    # una incidencia abierta que desaparece (el dato se corrige) se retira; la revisada se conserva
    storage.upsert_prices(conn, iid, [bar("2026-01-06", v=0)], "ibkr")
    quality.run_checks(conn, use_calendar=False)
    storage.upsert_prices(conn, iid, [bar("2026-01-06", v=500)], "ibkr")
    quality.run_checks(conn, use_calendar=False)
    rows = conn.execute("SELECT date, status FROM quality_issues").fetchall()
    assert [(r["date"], r["status"]) for r in rows] == [("2026-01-05", "real_event")]


def test_load_reviews_csv_reports_unmatched(conn, tmp_path):
    _issue(conn)
    f = tmp_path / "r.csv"
    f.write_text(
        "ticker,date,check,status,note\n"
        "SAN,2026-01-05,zero_volume,ignored,ok\n"
        "SAN,2030-01-01,big_jump,real_event,no existe\n"
    )
    applied, missing = storage.load_reviews_csv(conn, f)
    assert applied == 1 and missing == ["SAN 2030-01-01 big_jump"]


def test_init_db_migrates_old_quality_table(tmp_path):
    c = storage.connect(tmp_path / "old.db")
    c.executescript("""
        CREATE TABLE instruments (id INTEGER PRIMARY KEY, ticker TEXT NOT NULL UNIQUE, ib_symbol TEXT,
            isin TEXT, name TEXT, exchange TEXT NOT NULL DEFAULT 'BME', currency TEXT NOT NULL DEFAULT 'EUR');
        CREATE TABLE quality_issues (id INTEGER PRIMARY KEY, instrument_id INTEGER NOT NULL, date TEXT NOT NULL,
            check_name TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', detail TEXT, detected_at TEXT NOT NULL,
            UNIQUE (instrument_id, date, check_name, source));
        INSERT INTO instruments (ticker) VALUES ('SAN');
        INSERT INTO quality_issues (instrument_id, date, check_name, detected_at)
            VALUES (1, '2026-01-05', 'big_jump', 'x');
    """)
    storage.init_db(c)
    storage.init_db(c)  # repetirlo no falla
    assert c.execute("SELECT status FROM quality_issues").fetchone()["status"] == "open"
    c.close()
