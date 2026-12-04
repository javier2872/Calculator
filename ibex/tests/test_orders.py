import pytest

from ibex_data import config, storage
from ibex_data.cli import main
from ibex_data.strategies import momentum as portfolio
from ibex_data.strategies import orders

from .test_strategy_b import P, market, sessions, steady


def test_plan_orders_rounds_down_to_whole_shares():
    lines = orders.plan_orders({"REP": 0.071, "IBE": 0.071}, {"REP": 14.2, "IBE": 16.9}, 5000)
    by = {x.ticker: x for x in lines}
    assert by["REP"].target == 25  # 5000 × 0,071 / 14,2 = 25,0
    assert by["IBE"].target == 21  # 355 / 16,9 = 21,0…
    assert all(x.delta == x.target and x.current == 0 for x in lines)
    assert sum(x.target * x.price for x in lines) <= 5000 * 0.142


def test_plan_orders_against_current_holdings():
    lines = orders.plan_orders(
        {"REP": 0.5, "ELE": 0.5}, {"REP": 10.0, "ELE": 20.0, "SAN": 5.0}, 1000, {"REP": 60, "SAN": 30}
    )
    by = {x.ticker: x for x in lines}
    assert by["REP"].delta == -10  # tiene 60, objetivo 50
    assert by["ELE"].delta == 25  # no tiene, objetivo 25
    assert by["SAN"].target == 0 and by["SAN"].delta == -30  # fuera del objetivo: se vende entero
    assert by["SAN"].amount == pytest.approx(150.0)


def test_plan_orders_all_cash_sells_everything():
    lines = orders.plan_orders({}, {"REP": 10.0}, 1000, {"REP": 7})
    assert [(x.ticker, x.delta) for x in lines] == [("REP", -7)]


def test_plan_orders_errors():
    with pytest.raises(ValueError):
        orders.plan_orders({"REP": 0.5}, {"REP": 10.0}, 0)
    with pytest.raises(ValueError, match="no hay precio"):
        orders.plan_orders({"REP": 0.5}, {}, 1000)


def test_read_holdings(tmp_path):
    f = tmp_path / "cartera.csv"
    f.write_text("ticker,shares\nrep,10\nIBE,0\nREP,5\n\n", encoding="utf-8")
    assert orders.read_holdings(f) == {"REP": 15}
    bad = tmp_path / "mal.csv"
    bad.write_text("valor,cantidad\nREP,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ticker,shares"):
        orders.read_holdings(bad)
    neg = tmp_path / "neg.csv"
    neg.write_text("ticker,shares\nREP,-3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="negativas"):
        orders.read_holdings(neg)


def test_current_targets_match_strategy_b_now():
    n = 320
    m = market({"A": steady(n, 0.002), "B": steady(n, 0.001), "C": steady(n, 0.0005)})
    res = portfolio.run(m, P, cost=0.0)
    w = orders.current_targets(res)
    assert set(w) == {"A", "B"}  # top_n = 2
    assert all(x == pytest.approx(0.5 * res.scale[-1]) for x in w.values())


def test_current_targets_empty_when_filter_says_cash():
    n = 320
    down = steady(n, -0.002)
    res = portfolio.run(market({"A": down, "B": down, "C": down}), P, cost=0.0)
    assert orders.current_targets(res) == {}


def test_cli_strategy_b_orders(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "market_data.db")
    monkeypatch.setitem(config.STRATEGY_B, "params", P)
    conn = storage.connect(config.DB_PATH)
    storage.init_db(conn)
    days = sessions(321)
    for i, (t, daily) in enumerate((("AAA", 0.002), ("BBB", 0.001), ("CCC", 0.0005))):
        iid = storage.upsert_instrument(conn, t)
        px = 10.0 * (i + 1)
        for d in days:
            px *= 1 + daily
            conn.execute(
                "INSERT INTO prices_best (instrument_id, date, close, adj_close, price_source, built_at) "
                "VALUES (?, ?, ?, ?, 'test', 'now')",
                (iid, d, px, px),
            )
    conn.commit()
    conn.close()
    holdings = tmp_path / "cartera.csv"
    holdings.write_text("ticker,shares\nCCC,4\n", encoding="utf-8")
    assert main(["strategy-b-orders", "--capital", "5000", "--holdings", str(holdings)]) == 0
    out = capsys.readouterr().out
    assert "COMPRAR" in out and "VENDER 4" in out and "AAA" in out and "BBB" in out
    assert main(["strategy-b-orders", "--capital", "5000", "--holdings", str(tmp_path / "no_existe.csv")]) == 1
