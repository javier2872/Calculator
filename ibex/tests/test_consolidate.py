import pytest

from ibex_data import storage
from ibex_data.consolidate import build_best


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def bar(d, close=10.0, adj=None, v=1000):
    return {
        "date": d,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "adj_close": close if adj is None else adj,
        "volume": v,
    }


def best(conn, ticker):
    return {
        r["date"]: dict(r)
        for r in conn.execute(
            """SELECT p.* FROM prices_best p JOIN instruments i ON i.id = p.instrument_id
           WHERE i.ticker = ? ORDER BY p.date""",
            (ticker,),
        )
    }


def test_primary_wins_and_fallback_fills_missing_dates(conn):
    iid = storage.upsert_instrument(conn, "NTGY")
    storage.upsert_prices(conn, iid, [bar("2021-09-13", 21.98), bar("2021-09-15", 21.75)], "ibkr")
    storage.upsert_prices(
        conn, iid, [bar("2021-09-13", 99.0), bar("2021-09-14", 21.84, v=1468663), bar("2021-09-15", 99.0)], "yahoo"
    )
    summary = build_best(conn, "NTGY", adj_overrides={})
    rows = best(conn, "NTGY")
    assert rows["2021-09-13"]["close"] == 21.98 and rows["2021-09-13"]["price_source"] == "ibkr"
    assert rows["2021-09-14"]["close"] == 21.84 and rows["2021-09-14"]["price_source"] == "yahoo"
    assert "rellenada" in rows["2021-09-14"]["note"] and rows["2021-09-13"]["note"] is None
    assert summary["filled"] == 1 and summary["rows"] == 3


def test_fallback_rows_without_volume_are_not_used(conn):
    iid = storage.upsert_instrument(conn, "ROVI")
    storage.upsert_prices(conn, iid, [bar("2018-09-04", 16.6)], "ibkr")
    storage.upsert_prices(conn, iid, [bar("2018-09-04", 16.6), bar("2018-09-05", 16.6, v=0)], "yahoo")
    summary = build_best(conn, "ROVI", adj_overrides={})
    assert list(best(conn, "ROVI")) == ["2018-09-04"] and summary["skipped_no_trading"] == 1


def test_adj_close_override_only_before_cutoff(conn):
    iid = storage.upsert_instrument(conn, "IAG")
    storage.upsert_prices(
        conn, iid, [bar("2020-07-01", 1.6144, adj=1.2931), bar("2020-07-02", 1.6999, adj=1.6187)], "ibkr"
    )
    storage.upsert_prices(
        conn, iid, [bar("2020-07-01", 1.6144, adj=1.5374), bar("2020-07-02", 1.6999, adj=1.6188)], "yahoo"
    )
    summary = build_best(conn, "IAG", adj_overrides={"IAG": {"before": "2020-07-02"}})
    rows = best(conn, "IAG")
    assert rows["2020-07-01"]["adj_close"] == 1.5374 and rows["2020-07-01"]["adj_source"] == "yahoo"
    assert "defecto de ajuste" in rows["2020-07-01"]["note"]
    assert rows["2020-07-02"]["adj_close"] == 1.6187 and rows["2020-07-02"]["adj_source"] == "ibkr"
    assert rows["2020-07-01"]["close"] == 1.6144 and rows["2020-07-01"]["price_source"] == "ibkr"
    assert summary["adj_overrides"] == 1


def test_adj_override_without_fallback_data_keeps_primary(conn):
    iid = storage.upsert_instrument(conn, "IAG")
    storage.upsert_prices(conn, iid, [bar("2020-07-01", 1.6144, adj=1.2931)], "ibkr")
    build_best(conn, "IAG", adj_overrides={"IAG": {"before": "2020-07-02"}})
    assert best(conn, "IAG")["2020-07-01"]["adj_close"] == 1.2931


def test_rebuild_is_idempotent_and_replaces_old_rows(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [bar("2026-01-05"), bar("2026-01-06")], "ibkr")
    build_best(conn, adj_overrides={})
    build_best(conn, adj_overrides={})
    assert len(best(conn, "SAN")) == 2
    conn.execute("DELETE FROM prices_daily WHERE date = '2026-01-06'")
    build_best(conn, adj_overrides={})
    assert list(best(conn, "SAN")) == ["2026-01-05"]


def test_only_one_source_available(conn):
    iid = storage.upsert_instrument(conn, "SAN")
    storage.upsert_prices(conn, iid, [bar("2026-01-05")], "ibkr")
    assert build_best(conn, adj_overrides={})["rows"] == 1


def test_adj_override_rescales_when_fallback_lacks_the_date(conn):
    iid = storage.upsert_instrument(conn, "IAG")
    storage.upsert_prices(
        conn,
        iid,
        [bar("2020-06-01", 10, adj=1.0), bar("2020-06-02", 10, adj=1.1), bar("2020-06-03", 10, adj=1.2)],
        "ibkr",
    )
    storage.upsert_prices(conn, iid, [bar("2020-06-01", 10, adj=2.0), bar("2020-06-03", 10, adj=2.4)], "yahoo")
    summary = build_best(conn, "IAG", adj_overrides={"IAG": {"before": "2020-07-02"}})
    rows = best(conn, "IAG")
    assert rows["2020-06-02"]["adj_close"] == pytest.approx(2.2)  # 1.1 * (2.0/1.0)
    assert rows["2020-06-02"]["adj_source"] == "ibkr*yahoo" and "reescalado" in rows["2020-06-02"]["note"]
    assert summary["adj_rescaled"] == 1


def test_rescale_uses_next_ratio_for_the_first_dates(conn):
    iid = storage.upsert_instrument(conn, "IAG")
    storage.upsert_prices(conn, iid, [bar("2020-06-01", 10, adj=1.0), bar("2020-06-02", 10, adj=1.1)], "ibkr")
    storage.upsert_prices(conn, iid, [bar("2020-06-02", 10, adj=2.2)], "yahoo")
    build_best(conn, "IAG", adj_overrides={"IAG": {"before": "2020-07-02"}})
    assert best(conn, "IAG")["2020-06-01"]["adj_close"] == pytest.approx(2.0)
