from forex_data import storage


def test_load_reference_is_idempotent(conn, tmp_path):
    cur = tmp_path / "c.csv"
    cur.write_text("code,name,rate_series,cpi_series\nUSD,Dólar,R1,C1\nJPY,Yen,R2,\n", encoding="utf-8")
    pairs = tmp_path / "p.csv"
    pairs.write_text("pair,base,quote,cost_bp\nUSDJPY,USD,JPY,0.8\n", encoding="utf-8")
    assert storage.load_reference(conn, cur, pairs) == (2, 1)
    storage.load_reference(conn, cur, pairs)
    codes = [r["code"] for r in storage.series_rows(conn)]
    assert codes == ["CPI_USD", "RATE_JPY", "RATE_USD"]
    assert storage.pair_rows(conn)[0]["cost_bp"] == 0.8


def test_upsert_fx_and_last_date(conn, tmp_path):
    pairs = tmp_path / "p.csv"
    pairs.write_text("pair,base,quote,cost_bp\nEURUSD,EUR,USD,\n", encoding="utf-8")
    cur = tmp_path / "c.csv"
    cur.write_text("code,name,rate_series,cpi_series\n", encoding="utf-8")
    storage.load_reference(conn, cur, pairs)
    pid = storage.pair_rows(conn, "EURUSD")[0]["id"]
    rows = [{"date": "2026-01-02", "close": 1.1}, {"date": "2026-01-05", "close": 1.2}, {"date": "2026-01-06"}]
    assert storage.upsert_fx(conn, pid, rows, "ibkr_fx") == 2
    assert storage.upsert_fx(conn, pid, rows[:1], "ibkr_fx") == 1
    assert storage.last_fx_date(conn, pid, "ibkr_fx") == "2026-01-05"


def test_upsert_fx_hourly_and_last_ts(conn, tmp_path):
    pairs = tmp_path / "p.csv"
    pairs.write_text("pair,base,quote,cost_bp\nEURUSD,EUR,USD,\n", encoding="utf-8")
    cur = tmp_path / "c.csv"
    cur.write_text("code,name,rate_series,cpi_series\n", encoding="utf-8")
    storage.load_reference(conn, cur, pairs)
    pid = storage.pair_rows(conn, "EURUSD")[0]["id"]
    rows = [
        {"ts": "2026-12-04T09:00", "open": 1.1, "high": 1.11, "low": 1.09, "close": 1.1, "spread": 0.00005},
        {"ts": "2026-12-04T10:00", "close": 1.2, "spread": None},
        {"ts": "2026-12-04T11:00"},  # sin cierre: no se guarda
    ]
    assert storage.upsert_fx_hourly(conn, pid, rows, "ibkr_fx") == 2
    assert storage.upsert_fx_hourly(conn, pid, rows[:1], "ibkr_fx") == 1  # repetir no duplica
    assert storage.last_fx_ts(conn, pid, "ibkr_fx") == "2026-12-04T10:00"
    assert conn.execute("SELECT COUNT(*) FROM fx_hourly").fetchone()[0] == 2
    assert storage.upsert_fx(conn, pid, [{"date": "2026-12-04", "close": 1.1}], "ibkr_fx") == 1  # diario intacto
