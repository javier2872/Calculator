import json

import pytest

from ibex_data import config, storage
from ibex_data.strategies import evaluation, signals


@pytest.fixture
def conn():
    c = storage.connect(":memory:")
    storage.init_db(c)
    yield c
    c.close()


def make_prices(conn, ticker, closes, start_day=1):
    """Inserta prices_best con apertura = cierre del día anterior * 1.001 y adj_close = close."""
    iid = storage.upsert_instrument(conn, ticker)
    rows = []
    prev = closes[0]
    for k, cl in enumerate(closes):
        d = f"2025-{1 + (start_day + k - 1) // 28:02d}-{1 + (start_day + k - 1) % 28:02d}"
        rows.append((iid, d, prev * 1.001, cl, cl, cl, cl, 1000, "ibkr", "ibkr", None, "t"))
        prev = cl
    conn.executemany(
        "INSERT INTO prices_best (instrument_id, date, open, high, low, close, adj_close, volume, price_source,"
        " adj_source, note, built_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    conn.commit()
    return iid


def zigzag():
    # 40 sesiones de bajada, subida, bajada: produce cruces del MACD en ambos sentidos
    return ([100 - i for i in range(40)] + [60 + 2 * i for i in range(40)] + [140 - 2 * i for i in range(40)])


def test_run_strategy_creates_indicators_and_alternating_signals(conn):
    make_prices(conn, "SAN", zigzag())
    s = signals.run_strategy(conn, "SAN")
    assert s["buy"] >= 1 and s["sell"] >= 1
    kinds = [r["signal"] for r in conn.execute("SELECT signal FROM signals ORDER BY date")]
    assert kinds[0] == "buy" and all(a != b for a, b in zip(kinds, kinds[1:]))   # el cruce alterna
    f = json.loads(conn.execute("SELECT features FROM signals").fetchone()["features"])
    assert {"macd", "macd_signal", "macd_hist", "rsi", "rsi_flag", "eurusd_ret_20d", "ecb_minus_fed"} <= set(f)
    assert conn.execute("SELECT COUNT(*) FROM indicators_daily").fetchone()[0] == len(zigzag())


def test_run_strategy_is_idempotent_and_respects_from(conn):
    make_prices(conn, "SAN", zigzag())
    signals.run_strategy(conn, "SAN")
    n = conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
    signals.run_strategy(conn, "SAN")
    assert conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0] == n
    last = conn.execute("SELECT MAX(date) d FROM signals").fetchone()["d"]
    signals.run_strategy(conn, "SAN", start=last)
    assert conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0] == n   # reemplaza desde esa fecha


def test_signal_uses_no_future_data(conn):
    closes = zigzag()
    make_prices(conn, "SAN", closes)
    signals.run_strategy(conn, "SAN")
    full = [(r["date"], r["signal"]) for r in conn.execute("SELECT date, signal FROM signals ORDER BY date")]
    conn.execute("DELETE FROM prices_best WHERE date > (SELECT date FROM prices_best ORDER BY date LIMIT 1 OFFSET 99)")
    conn.commit()
    signals.run_strategy(conn, "SAN")
    cut = [(r["date"], r["signal"]) for r in conn.execute("SELECT date, signal FROM signals ORDER BY date")]
    assert cut == [x for x in full if x[0] <= cut[-1][0]] and len(cut) > 0


def test_context_uses_only_data_known_at_the_date(conn):
    fx = storage.upsert_fx_pair(conn, "EURUSD", "EUR", "USD")
    storage.upsert_fx(conn, fx, [{"date": f"2025-01-{d:02d}", "close": 1.0 + d / 100} for d in range(1, 29)], "s")
    ecb = storage.upsert_macro_series(conn, "ECB_DFR")
    fed = storage.upsert_macro_series(conn, "FED_FUNDS")
    storage.upsert_macro_obs(conn, ecb, [("2025-01-01", 3.0), ("2025-01-20", 2.5)], "t")
    storage.upsert_macro_obs(conn, fed, [("2025-01-01", 4.0)], "t")
    ctx = signals.Context(conn)
    early = ctx.at("2025-01-10")
    assert early["eurusd_ret_20d"] is None and early["ecb_minus_fed"] == pytest.approx(-1.0)
    late = ctx.at("2025-01-25")
    assert late["eurusd_ret_20d"] == pytest.approx(1.25 / 1.05 - 1) and late["ecb_minus_fed"] == pytest.approx(-1.5)


def test_evaluate_enters_next_open_applies_costs_and_alternates(conn):
    iid = make_prices(conn, "SAN", zigzag())
    signals.run_strategy(conn, "SAN")
    cfg = config.STRATEGY_A
    summary = evaluation.evaluate(conn, cfg["name"], cfg["version"], cost=0.001)
    assert summary["trades"] >= 1
    t = conn.execute("SELECT * FROM trades ORDER BY entry_date").fetchone()
    sig = conn.execute("SELECT date FROM signals WHERE signal = 'buy' ORDER BY date").fetchone()["date"]
    assert t["entry_date"] > sig                                     # nunca el día de la propia señal
    assert t["net_ret"] == pytest.approx(t["exit_price"] * 0.999 / (t["entry_price"] * 1.001) - 1)
    assert t["net_ret"] < t["gross_ret"]
    out = conn.execute("SELECT * FROM signal_outcomes").fetchall()
    assert len(out) == conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0]


def test_open_position_is_marked_to_last_close(conn):
    make_prices(conn, "SAN", [100 - i for i in range(40)] + [60 + 2 * i for i in range(40)])
    signals.run_strategy(conn, "SAN")
    evaluation.evaluate(conn, "macd_rsi_tendencia", "1.0")
    t = conn.execute("SELECT * FROM trades").fetchall()
    assert t and t[-1]["status"] == "open" and t[-1]["exit_price"] == pytest.approx(60 + 2 * 39)


def test_report_structure(conn):
    make_prices(conn, "SAN", zigzag())
    signals.run_strategy(conn, "SAN")
    evaluation.evaluate(conn, "macd_rsi_tendencia", "1.0")
    r = evaluation.report(conn, "macd_rsi_tendencia", "1.0")
    assert r["n_trades"] >= 1 and 0 <= r["win_rate"] <= 1
    assert r["per_instrument"][0]["ticker"] == "SAN" and "buy" in r["outcomes"]
    assert evaluation.report(conn, "otra", "9")["n_trades"] == 0
