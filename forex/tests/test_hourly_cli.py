from datetime import datetime, timedelta

from forex_data import config, storage
from forex_data.cli import data, main


class FakeHourlySource:
    """Fuente horaria simulada: una vela por hora con spread fijo; puede fallar en un par."""

    name = "ibkr_fx"

    def __init__(self, fail_pair=None):
        self.calls = []
        self.fail_pair = fail_pair

    def fetch_hourly(self, pair, start, end, chunk_days=30):
        self.calls.append((pair, start, end, chunk_days))
        if pair == self.fail_pair:
            raise RuntimeError("sin permiso")
        out, ts = [], start
        while ts < end:
            out.append(
                {
                    "ts": ts.strftime("%Y-%m-%dT%H:%M"),
                    "open": 1.1,
                    "high": 1.1,
                    "low": 1.1,
                    "close": 1.1,
                    "spread": 0.0001,
                }
            )
            ts += timedelta(hours=1)
        return out

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _db(tmp_path):
    conn = storage.connect(tmp_path / "fx.db")
    storage.init_db(conn)
    cur = tmp_path / "c.csv"
    cur.write_text("code,name,rate_series,cpi_series\nUSD,Dólar,R,\nEUR,Euro,R2,\nGBP,Libra,R3,\n", encoding="utf-8")
    pairs = tmp_path / "p.csv"
    pairs.write_text("pair,base,quote,cost_bp\nEURUSD,EUR,USD,1\nGBPUSD,GBP,USD,1\n", encoding="utf-8")
    storage.load_reference(conn, cur, pairs)
    return conn


def test_hourly_backfill_and_incremental(tmp_path):
    conn = _db(tmp_path)
    src = FakeHourlySource(fail_pair="GBPUSD")
    s = data.collect_fx_hourly(conn, src, years=1, pair=None)
    assert s["ok"] == 1 and s["error"] == 1 and s["rows"] > 8000  # un par que falla no detiene al resto
    pid = storage.pair_rows(conn, "EURUSD")[0]["id"]
    last = storage.last_fx_ts(conn, pid, "ibkr_fx")
    src2 = FakeHourlySource()
    data.collect_fx_hourly(conn, src2, years=1, pair="EURUSD", incremental=True)
    _, start, _, chunk = src2.calls[0]
    assert start == datetime.fromisoformat(last) - timedelta(days=1)  # solo desde la última hora (un día de solape)
    assert chunk == config.HOURLY_CHUNK_DAYS
    log = conn.execute("SELECT source, status FROM fetch_log ORDER BY id").fetchall()
    assert {r["source"] for r in log} == {"ibkr_fx_1h"} and {r["status"] for r in log} == {"ok", "error"}


def test_status_shows_hourly(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "fx.db")
    conn = _db(tmp_path)
    data.collect_fx_hourly(conn, FakeHourlySource(), years=1, pair="EURUSD")
    conn.close()
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Horas" in out and "EURUSD" in out and "0.91 pb" in out  # 0,0001 / 1,1 = 0,91 puntos básicos


def test_hourly_commands_registered(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "fx.db")
    _db(tmp_path).close()
    monkeypatch.setattr(data, "IBKRFxSource", lambda *a, **k: FakeHourlySource())
    assert main(["fx-backfill-hourly", "--years", "1", "--pair", "EURUSD"]) == 0
    out = capsys.readouterr().out
    assert "minutos" in out and "EURUSD" in out
    assert main(["fx-update-hourly", "--pair", "EURUSD"]) == 0
