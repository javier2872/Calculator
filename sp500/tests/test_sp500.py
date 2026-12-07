from datetime import date, timedelta

import pytest

from sp500_data import config, storage, universe
from sp500_data.cli import collect, data, main

CSV = """ticker,start_date,end_date
AAPL,1982-11-30,
BRK.B,2010-02-16,
OLD,2005-01-01,2017-06-19
GONE,2000-01-01,2010-01-01
BACK,2012-01-01,2018-01-01
BACK,2020-06-01,
"""


def test_parse_constituents_and_symbols():
    ps = universe.parse_constituents(CSV)
    assert len(ps) == 6 and ps[0] == universe.Period("AAPL", "1982-11-30", None)
    assert universe.ib_symbol("BRK.B") == "BRK B" and universe.ib_symbol("BF-B") == "BF B"
    assert universe.members_on(ps, "2019-01-01") == {"AAPL", "BRK.B"}  # OLD salió en 2017, BACK volvió en 2020
    assert universe.members_on(ps, "2017-06-19") == {"AAPL", "BRK.B", "BACK"}  # el día de salida ya no cuenta
    with pytest.raises(ValueError, match="columnas"):
        universe.parse_constituents("symbol,from\nAAPL,2020-01-01\n")


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "sp500.db")
    f = tmp_path / "comp.csv"
    f.write_text(CSV, encoding="utf-8")
    assert main(["load-universe", "--file", str(f)]) == 0
    return storage.connect(config.DB_PATH), f


def test_load_universe_is_idempotent_and_filters_since_2016(db, capsys):
    conn, f = db
    assert main(["load-universe", "--file", str(f)]) == 0
    assert conn.execute("SELECT COUNT(*) FROM index_membership").fetchone()[0] == 6
    out = capsys.readouterr().out
    assert "5 valores y 6 periodos" in out
    tickers = [r["ticker"] for r in storage.instrument_rows(conn, since=config.MEMBERS_SINCE)]
    assert tickers == ["AAPL", "BACK", "BRK.B", "OLD"]  # GONE salió antes de 2016: no se descarga
    assert storage.instrument_rows(conn, "BRK.B")[0]["ib_symbol"] == "BRK B"


class FakeSource:
    name = "ibkr"

    def __init__(self, missing=("OLD",)):
        self.missing = set(missing)
        self.calls = []

    def fetch_daily(self, symbol, start, end):
        self.calls.append((symbol, start))
        if symbol in self.missing:
            raise LookupError(f"IB no reconoce {symbol}")
        d, out = start, []
        while d <= end:
            if d.weekday() < 5:
                out.append({"date": d, "adj_close": 100.0, "volume": 1000})
            d += timedelta(days=1)
        return out

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_collect_skips_failures_and_updates_incrementally(db):
    conn, _ = db
    src = FakeSource()
    s = collect(conn, src, years=1)
    assert s["ok"] == 3 and s["error"] == 1  # OLD ya no cotiza: error, y se sigue con el resto
    log = {r["item"]: r["status"] for r in conn.execute("SELECT item, status FROM fetch_log")}
    assert log["OLD"] == "error" and log["AAPL"] == "ok"
    src2 = FakeSource()
    collect(conn, src2, years=1, ticker="AAPL", incremental=True)
    assert src2.calls[0][1] >= date.today() - timedelta(days=config.UPDATE_OVERLAP_DAYS + 3)


def test_coverage_counts_member_days_and_suspicious(db):
    conn, _ = db
    iid = {r["ticker"]: r["id"] for r in conn.execute("SELECT id, ticker FROM instruments")}
    days = ["2017-01-03", "2017-06-16", "2018-06-01", "2021-01-04"]
    for t in ("AAPL", "BRK.B"):
        storage.upsert_prices(conn, iid[t], [{"date": d, "adj_close": 10.0} for d in days], "ibkr")
    storage.upsert_prices(conn, iid["OLD"], [{"date": "2021-01-04", "adj_close": 5.0}], "ibkr")  # otra empresa
    cov = universe.coverage(conn, "2016-01-01")
    assert cov.tickers == 4 and cov.with_prices == 3
    assert cov.current_without == ["BACK"]  # sigue en el índice y sin precios: revisar el símbolo
    assert cov.suspicious == ["OLD"]  # precios solo después de salir del índice
    # días-valor dentro del índice: AAPL 4, BRK.B 4, OLD 2 (antes del 2017-06-19), BACK 3 (2017, 2017, 2021)
    assert cov.member_days == 13 and cov.member_days_priced == 8


def test_status_and_set_symbol(db, capsys):
    conn, _ = db
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Cobertura desde 2016-01-01: 0 de 4 valores" in out and "ejecuta prices-backfill" in out
    assert main(["set-symbol", "--ticker", "brk.b", "--ib-symbol", "BRK B@NYSE"]) == 0
    assert storage.instrument_rows(conn, "BRK.B")[0]["ib_symbol"] == "BRK B@NYSE"
    assert main(["set-symbol", "--ticker", "NOPE", "--ib-symbol", "X"]) == 1


def test_prices_and_benchmark_commands_with_fake_ib(db, monkeypatch, capsys):
    conn, _ = db
    monkeypatch.setattr(data, "_ibkr", lambda: FakeSource())
    assert main(["prices-backfill", "--years", "1"]) == 0
    out = capsys.readouterr().out
    assert "4 valores × 1 petición" in out and "'error': 1" in out
    assert main(["benchmark-backfill", "--years", "1"]) == 0
    n = conn.execute("SELECT COUNT(*) FROM benchmark_daily WHERE symbol = 'SPY'").fetchone()[0]
    assert n > 200
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Referencia SPY" in out and "Siguen en el índice y NO tienen precios" not in out
    assert "Salieron del índice y no tienen precios (lo esperable si ya no cotizan): 1." in out


def test_ib_source_is_usd_adjusted_only():
    src = data._ibkr()
    assert src.currency == "USD" and src.adjusted_only and src.primary_exchange == ""


def test_short_list():
    assert data._short(["A", "B"]) == "A, B"
    assert data._short([str(i) for i in range(35)], n=30).endswith("… y 5 más")
