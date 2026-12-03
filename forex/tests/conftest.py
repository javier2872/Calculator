import math
from datetime import date, timedelta

import pytest

from forex_data import storage


def sessions(n, start=date(2015, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


@pytest.fixture
def filled(conn, tmp_path):
    """Base con 3 pares (EURUSD, USDJPY, GBPUSD), 4 monedas y tipos mensuales de EUR, USD y JPY."""
    cur = tmp_path / "cur.csv"
    cur.write_text(
        "code,name,rate_series,cpi_series\nUSD,Dólar,RUS,CUS\nEUR,Euro,REU,CEU\nJPY,Yen,RJP,\nGBP,Libra,,\n",
        encoding="utf-8",
    )
    pairs = tmp_path / "pairs.csv"
    pairs.write_text("pair,base,quote,cost_bp\nEURUSD,EUR,USD,1\nUSDJPY,USD,JPY,1\nGBPUSD,GBP,USD,\n", encoding="utf-8")
    storage.load_reference(conn, cur, pairs)
    d = sessions(1700)
    paths = {
        "EURUSD": [1.10 * math.exp(0.0002 * t + 0.01 * math.sin(t / 15)) for t in range(len(d))],
        "USDJPY": [110 * math.exp(-0.0001 * t + 0.02 * math.sin(t / 40)) for t in range(len(d))],
        "GBPUSD": [1.30 * math.exp(0.015 * math.sin(t / 7)) for t in range(len(d))],
    }
    for p, px in paths.items():
        pid = conn.execute("SELECT id FROM fx_pairs WHERE pair = ?", (p,)).fetchone()["id"]
        storage.upsert_fx(
            conn, pid, [{"date": x, "open": v, "high": v, "low": v, "close": v} for x, v in zip(d, px)], "test"
        )
    months = sorted({x[:7] + "-01" for x in d})
    for code, level in (
        ("RATE_USD", 2.0),
        ("RATE_EUR", 0.0),
        ("RATE_JPY", -0.1),
        ("CPI_USD", 100.0),
        ("CPI_EUR", 100.0),
    ):
        sid = conn.execute("SELECT id FROM macro_series WHERE code = ?", (code,)).fetchone()["id"]
        storage.upsert_macro_obs(conn, sid, [(mm, level + 0.01 * i) for i, mm in enumerate(months)], "test")
    return conn
