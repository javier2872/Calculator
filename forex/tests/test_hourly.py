import math
from datetime import datetime, timedelta

import pytest

from forex_data import config, hourly, storage
from forex_data.cli import main


def hours_from(start: str, n: int) -> list[str]:
    t0 = datetime.fromisoformat(start)
    return [(t0 + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(n)]


def market(closes: dict, hours: list[str], highs=None, lows=None, spread_bp=0.5, carry=0.0) -> hourly.HourlyMarket:
    pairs = sorted(closes)
    m = hourly.HourlyMarket(
        hours,
        pairs,
        {p: p[:3] for p in pairs},
        {p: p[3:] for p in pairs},
        {p: list(closes[p]) for p in pairs},
        {p: list((highs or closes)[p]) for p in pairs},
        {p: list((lows or closes)[p]) for p in pairs},
        {p: list(closes[p]) for p in pairs},
        {p: [spread_bp] * len(hours) for p in pairs},
        {p: [True] * len(hours) for p in pairs},
    )
    m.carry = {p: [carry] * len(hours) for p in pairs}
    m.usd_per_quote = {p: [1.0] * len(hours) for p in pairs}
    return m


def test_order_cost_small_vs_large_order():
    small = hourly.order_cost_frac(600, spread_bp=0.4)
    assert small == pytest.approx(0.2e-4 + 2 / 600 + 1.5e-4)  # medio spread + mínimo de 2 USD + lote impar
    large = hourly.order_cost_frac(25_000, spread_bp=0.4)
    assert large == pytest.approx(0.2e-4 + 2 / 25_000)  # 0,2 pb serían 0,5 USD: manda el mínimo; sin lote impar
    assert hourly.order_cost_frac(0, 1.0) == 0.0


def test_london_breakout_enters_on_break_and_exits_at_16():
    hs = hours_from("2026-12-01T00:00", 48)
    c = [1.10] * 48
    hi = [1.101] * 48
    lo = [1.099] * 48
    c[8], hi[8] = 1.105, 1.106  # rompe por arriba a las 08:00
    c[9:15] = [1.104] * 6
    m = market({"EURUSD": c}, hs, {"EURUSD": hi}, {"EURUSD": lo})
    pos = hourly.london_breakout(m, "EURUSD")
    assert pos[7] == 0 and pos[8] == 1 and pos[14] == 1
    assert pos[15] == 0  # cierre a las 16:00 UTC (cierre de la vela de las 15:00)
    assert all(x == 0 for x in pos[24:])  # el día siguiente no hay ruptura


def test_extreme_hour_reverses_for_four_hours():
    n = 400
    hs = hours_from("2026-11-01T00:00", n)
    c = [1.0 + 0.0001 * (i % 2) for i in range(n)]
    c[300] = c[299] * 1.01  # una hora extrema al alza
    c[301:] = [c[300]] * (n - 301)
    pos = hourly.extreme_reversal(market({"EURUSD": c}, hs), "EURUSD")
    assert pos[299] == 0 and pos[300:304] == [-1.0] * 4 and pos[304] == 0


def test_bollinger_and_ma_cross():
    hs = hours_from("2026-11-01T00:00", 160)
    c = [1.0 + 0.0001 * math.sin(i) for i in range(160)]
    c[50] = 0.99  # muy por debajo de la banda: compra
    pos = hourly.bollinger_reversion(market({"EURUSD": c}, hs), "EURUSD")
    assert pos[50] == 1.0 and pos[52] == 0.0
    up = [1.0 + 0.001 * i for i in range(160)]
    assert hourly.ma_cross(market({"EURUSD": up}, hs), "EURUSD")[-1] == 1.0
    assert hourly.ma_cross(market({"EURUSD": up[::-1]}, hs), "EURUSD")[-1] == -1.0


def test_simulation_timing_costs_and_carry():
    hs = hours_from("2026-12-01T18:00", 8)  # incluye las 22:00 UTC (cambio de día)
    c = [1.0, 1.0, 1.0, 1.01, 1.02, 1.02, 1.02, 1.02]
    m = market({"EURUSD": c}, hs, carry=0.0001)
    pos = {"EURUSD": [1.0] + [1.0] * 7}  # decidido al cierre de la hora 0
    free = hourly.simulate_hourly(m, pos, 1e9, with_costs=False)
    assert free.rets[1] == 0  # aún no se ha operado
    assert free.rets[2] == 0  # operado al cierre de la hora 1: cuenta desde la hora 2 (precio sin cambios)
    assert free.rets[3] == pytest.approx(0.01)
    assert free.rets[4] == pytest.approx(1.02 / 1.01 - 1 + 0.0001)  # la hora 4 es la de las 22:00 UTC: carry
    assert free.orders == 1 and free.carry_total == pytest.approx(0.0001)
    paid = hourly.simulate_hourly(m, pos, 600)
    assert paid.rets[2] == pytest.approx(-hourly.order_cost_frac(600, 0.5))
    assert paid.cost_total == pytest.approx(hourly.order_cost_frac(600, 0.5))


def test_flip_long_to_short_moves_twice_and_returns_are_per_capital():
    hs = hours_from("2026-12-01T00:00", 6)
    m = market({"EURUSD": [1.0] * 6, "GBPUSD": [1.0] * 6}, hs)
    pos = {"EURUSD": [1, -1, -1, -1, -1, -1], "GBPUSD": [0] * 6}
    r = hourly.simulate_hourly(m, pos, 600)
    assert r.orders == 2
    first = hourly.order_cost_frac(600, 0.5)
    second = 2 * hourly.order_cost_frac(1200, 0.5)
    assert r.cost_total == pytest.approx((first + second) / 2)  # 2 pares: cada uno pesa la mitad


def test_strategies_do_not_look_ahead():
    n = 600
    hs = hours_from("2026-10-01T00:00", n)
    c = [1.0 + 0.002 * math.sin(i / 7) + 0.0005 * math.sin(i * 1.3) for i in range(n)]
    hi = [x * 1.0005 for x in c]
    lo = [x * 0.9995 for x in c]
    base = market({"EURUSD": c}, hs, {"EURUSD": hi}, {"EURUSD": lo})
    cut = 450
    bumped = market(
        {"EURUSD": c[:cut] + [x * 1.05 for x in c[cut:]]},
        hs,
        {"EURUSD": hi[:cut] + [x * 1.05 for x in hi[cut:]]},
        {"EURUSD": lo[:cut] + [x * 1.05 for x in lo[cut:]]},
    )
    for name, _, fn in hourly.STRATEGIES:
        assert fn(base, "EURUSD")[:cut] == fn(bumped, "EURUSD")[:cut], name


def _db_with_hourly(tmp_path, n=24 * 60):
    conn = storage.connect(tmp_path / "fx.db")
    storage.init_db(conn)
    cur = tmp_path / "c.csv"
    cur.write_text("code,name,rate_series,cpi_series\nUSD,Dólar,R,\nEUR,Euro,R2,\nGBP,Libra,R3,\n", encoding="utf-8")
    pairs = tmp_path / "p.csv"
    pairs.write_text("pair,base,quote,cost_bp\nEURUSD,EUR,USD,1\nGBPUSD,GBP,USD,1\n", encoding="utf-8")
    storage.load_reference(conn, cur, pairs)
    for k, p in enumerate(("EURUSD", "GBPUSD")):
        pid = storage.pair_rows(conn, p)[0]["id"]
        rows = []
        for i, h in enumerate(hours_from("2026-09-01T00:00", n)):
            if k == 1 and i == 5:
                continue  # una hora sin vela en GBPUSD: se arrastra el precio
            x = (1.1 + 0.2 * k) * (1 + 0.003 * math.sin(i / 9 + k))
            rows.append({"ts": h, "open": x, "high": x * 1.001, "low": x * 0.999, "close": x, "spread": x * 0.5e-4})
        storage.upsert_fx_hourly(conn, pid, rows, "ibkr_fx")
    return conn


def test_load_hourly_market_fills_gaps(tmp_path):
    m = hourly.load_hourly_market(_db_with_hourly(tmp_path))
    assert m.pairs == ["EURUSD", "GBPUSD"] and len(m.hours) == 24 * 60
    assert m.has_bar["GBPUSD"][5] is False and m.close["GBPUSD"][5] == m.close["GBPUSD"][4]
    assert m.spread_bp["EURUSD"][10] == pytest.approx(0.5)
    assert all(x == 0 for x in m.carry["EURUSD"])  # sin datos diarios ni tipos: carry 0


def test_lab_hourly_command(tmp_path, monkeypatch, capsys):
    _db_with_hourly(tmp_path).close()
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "fx.db")
    assert main(["lab-hourly", "--capital", "5000"]) == 0
    out = capsys.readouterr().out
    assert "5,000 € sin apalancar" in out and "25.000 USD por par" in out and "Sin costes" in out
    assert out.count("Ruptura del rango asiático") == 3


def test_catalog_v2_has_all_requested_strategies():
    names = [n for n, _, _ in hourly.STRATEGIES]
    assert len(names) == 31 and len(set(names)) == 31
    fams = {f for _, f, _ in hourly.STRATEGIES}
    assert fams == {"Intradía", "Indicadores", "Velas", "Carry", "Combinadas", "Soportes"}
    for wanted in (
        "RSI 14",
        "MACD",
        "Ichimoku",
        "Estocástico",
        "envolvente",
        "Qstick",
        "Carry por pares",
        "Carry + MACD + Ichimoku",
        "Tendencia diaria",
    ):
        assert any(wanted in n for n in names), wanted


def test_carry_filters_and_agreement():
    hs = hours_from("2026-12-01T00:00", 4)
    m = market({"EURUSD": [1.0] * 4}, hs, carry=-0.0001)  # EUR paga menos que USD: el carry va en corto
    assert hourly.carry_by_pair(m, "EURUSD") == [-1.0] * 4

    def against(m, p):
        return [0.0, 1.0, -1.0, 1.0]  # +1 va en contra del carry (corto)

    assert hourly.carry_filtered(against)(m, "EURUSD") == [-1.0, 0.0, -1.0, 0.0]

    def a(m, p):
        return [1.0, 1.0, -1.0, 0.0]

    def b(m, p):
        return [1.0, -1.0, -1.0, 1.0]

    assert hourly.agree(a, b)(m, "EURUSD") == [1.0, 0.0, -1.0, 0.0]


def test_daily_trend_rsi_entry_only_buys_in_uptrend():
    n = 24 * 80
    hs = hours_from("2026-08-01T00:00", n)
    c = [1.0 + 0.0004 * (i // 24) + (-0.004 if i % 24 in (10, 11, 12) else 0.0) for i in range(n)]  # sube cada día
    pos = hourly.daily_trend_rsi_entry(market({"EURUSD": c}, hs), "EURUSD")
    assert any(x > 0 for x in pos) and all(x >= 0 for x in pos)


def test_all_strategies_run_on_small_market():
    n = 24 * 70
    hs = hours_from("2026-08-01T00:00", n)
    c = [1.1 * (1 + 0.003 * math.sin(i / 9)) for i in range(n)]
    o = [c[0]] + c[:-1]
    hi = [max(a, b) * 1.0004 for a, b in zip(o, c)]
    lo = [min(a, b) * 0.9996 for a, b in zip(o, c)]
    m = market({"EURUSD": c}, hs, {"EURUSD": hi}, {"EURUSD": lo}, carry=0.0001)
    m.open = {"EURUSD": o}
    for name, _, fn in hourly.STRATEGIES:
        pos = fn(m, "EURUSD")
        assert len(pos) == n and set(pos) <= {-1.0, 0.0, 1.0}, name
