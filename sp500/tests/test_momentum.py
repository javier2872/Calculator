"""Estrategia M (momentum 6-1): elección mensual, salidas del índice y cálculo de órdenes."""

from datetime import date, timedelta

import pytest

from sp500_data import config, storage
from sp500_data.cli import main
from sp500_data.strategies import momentum, orders

P = {"lookback": 10, "skip": 2, "top_n": 2}


def _sessions(start: str, n: int) -> list[str]:
    d, out = date.fromisoformat(start), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "sp500.db")
    c = storage.connect(config.DB_PATH)
    storage.init_db(c)
    days = _sessions("2026-01-01", 45)  # 2 de enero a 5 de marzo
    growth = {"AAA": 0.03, "BBB": 0.02, "CCC": 0.01, "DDD": -0.01, "PARA": 0.10, "OUT": 0.05}
    periods = []
    for tk, g in growth.items():
        iid = storage.upsert_instrument(c, tk, tk)
        rows = [{"date": d, "adj_close": 100 * (1 + g) ** n} for n, d in enumerate(days)]
        if tk == "DDD":
            rows = rows[5:]  # empieza más tarde: le faltan sesiones al principio
        storage.upsert_prices(c, iid, rows, "ibkr")
        periods.append((iid, "2000-01-01", "2026-02-10" if tk == "OUT" else None))
    storage.replace_membership(c, periods, config.CONSTITUENTS_SOURCE)
    return c


def test_decision_dates_and_picks(conn):
    m = momentum.load_market(conn)
    ds = [m.dates[t] for t in momentum.decision_dates(m)]
    assert ds == ["2026-01-30", "2026-02-27"]  # 5 de marzo no es fin de mes
    t = m.dates.index("2026-01-30")
    # PARA está excluido; OUT aún está en el índice el 30 de enero y sube más que AAA
    assert [tk for tk, _ in momentum.picks(m, t, P)] == ["OUT", "AAA"]
    s = momentum.score(m, m.tickers.index("AAA"), t, P)
    assert s == pytest.approx(1.03**8 - 1)  # precio de t-2 / precio de t-10
    assert momentum.score(m, m.tickers.index("DDD"), m.dates.index("2026-01-15"), P) is None
    t2 = m.dates.index("2026-02-27")
    assert [tk for tk, _ in momentum.picks(m, t2, P)] == ["AAA", "BBB"]  # OUT salió el 10 de febrero
    assert momentum.picks(m, t2, {**P, "top_n": 5}) == []  # no hay 5 candidatos: no se invierte


def test_current_sells_what_left_the_index(conn):
    m = momentum.load_market(conn)
    n = m.dates.index("2026-01-30") + 1  # datos hasta el 30 de enero
    m.dates, m.prices = m.dates[:n], [row[:n] for row in m.prices]
    m.last = [min(x, n - 1) for x in m.last]
    dec = momentum.current(m, P)
    assert dec and dec.date == "2026-01-30" and dec.weights == {"OUT": 0.5, "AAA": 0.5}
    m2 = momentum.load_market(conn)
    m2.periods["AAA"] = [("2000-01-01", "2026-03-02")]  # AAA sale del índice después de la decisión de febrero
    dec2 = momentum.current(m2, P)
    assert dec2 and dec2.date == "2026-02-27" and dec2.weights == {"BBB": 0.5} and dec2.removed == ["AAA"]


def test_plan_orders_whole_and_fractional(tmp_path):
    w, px = {"AAA": 0.5, "BIG": 0.5}, {"AAA": 100.0, "BIG": 3000.0, "OLD": 50.0}
    whole = {x.ticker: x for x in orders.plan_orders(w, px, 5000, {"OLD": 3, "AAA": 10})}
    assert whole["AAA"].target == 25 and whole["AAA"].delta == 15
    assert whole["BIG"].target == 0  # no cabe ni una acción entera
    assert whole["OLD"].delta == -3 and whole["OLD"].amount == 150
    frac = {x.ticker: x for x in orders.plan_orders(w, px, 5000, fractions=True)}
    assert frac["BIG"].target == 0.8333 and frac["AAA"].target == 25
    with pytest.raises(ValueError, match="precio"):
        orders.plan_orders({"ZZZ": 1.0}, px, 1000)
    f = tmp_path / "c.csv"
    f.write_text("ticker,shares\naaa,1.5\nbbb,0\n", encoding="utf-8")
    assert orders.read_holdings(f) == {"AAA": 1.5}
    f.write_text("ticker,shares\nAAA,-1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="negativas"):
        orders.read_holdings(f)


def test_commands(conn, tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(config.STRATEGY_M, "params", P)
    assert main(["momentum-now"]) == 0
    out = capsys.readouterr().out
    assert "Última decisión: 2026-02-27" in out and "AAA" in out and "PARA" not in out
    f = tmp_path / "cartera.csv"
    f.write_text("ticker,shares\nDDD,4\n", encoding="utf-8")
    assert main(["momentum-orders", "--capital", "1000", "--holdings", str(f), "--fractions"]) == 0
    out = capsys.readouterr().out
    assert "VENDER 4" in out and "con fracciones" in out
    assert main(["momentum-orders", "--capital", "0"]) == 1
