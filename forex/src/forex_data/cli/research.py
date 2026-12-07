"""Comandos de investigación: laboratorio de estrategias y pesos actuales de una estrategia."""

from __future__ import annotations

from .. import config, hourly
from ..market import load_market
from ..strategies import catalog, lab


def register(sub) -> dict:
    p = sub.add_parser("lab")
    p.add_argument("--from", dest="start", default=config.EVAL_START)
    p.add_argument("--split", default=config.SPLIT_DATE)
    p = sub.add_parser("lab-hourly", help="laboratorio por horas con costes reales de IB")
    p.add_argument("--capital", type=float, default=5000.0, help="capital en euros del primer escenario")
    p = sub.add_parser("positions")
    p.add_argument("--strategy", required=True, help="nombre (o parte del nombre) de la estrategia")
    return {"lab": run_lab, "lab-hourly": run_lab_hourly, "positions": positions}


def _pct(v, width=8):
    return f"{v:>{width}.1%}" if v is not None else f"{'-':>{width}}"


def _num(v, width=8):
    return f"{v:>{width}.2f}" if v is not None else f"{'-':>{width}}"


def _market(conn):
    m = load_market(conn)
    if not m.dates:
        print("No hay precios: ejecuta fx-backfill o import-fx-csv.")
    return m


def run_lab(conn, args):
    m = _market(conn)
    if not m.dates:
        return 1
    rows = lab.evaluate(m, start=args.start, split=args.split)
    luck = lab.luck_threshold(rows)
    missing = [c for c in m.currencies if not any(x is not None for x in m.rate.get(c, []))]
    print(f"Datos: {m.dates[0]} -> {m.dates[-1]} · {len(m.pairs)} pares · monedas: {', '.join(m.currencies)}")
    print(f"Evaluado desde {args.start}; elección antes de {args.split} y validación después. Costes por par y carry.")
    if missing:
        print(f"Sin tipos de interés (carry = 0 y sin estrategias de carry): {', '.join(missing)}")
    if luck is not None:
        print(f"{len(rows)} estrategias: Sharpe anual que daría la mejor SOLO por suerte: {luck:.2f}")
    print(
        f"\n{'':48}{'Anual':>8}{'Vol.':>7}{'Sharpe':>8}{'CaídaMáx':>10}{'Covid':>8}{'2022':>8}"
        f"{'Sh antes':>9}{'Sh desp.':>9}{'P.real':>8}{'Coste×2,5':>10}"
    )
    empty = [r for r in rows if r.gross == 0]
    for r in sorted([r for r in rows if r.gross > 0], key=lambda x: -(x.sharpe if x.sharpe is not None else -9)):
        prob = f"{r.prob_real:>8.0%}" if r.prob_real is not None else f"{'-':>8}"
        print(
            f"{(r.family + ' · ' + r.name)[:48]:48}{_pct(r.cagr)}{r.vol:>7.1%}{_num(r.sharpe)}{_pct(r.mdd, 10)}"
            f"{_pct(r.covid)}{_pct(r.y2022)}{_num(r.sharpe_in, 9)}{_num(r.sharpe_out, 9)}{prob}"
            f"{_num(r.sharpe_costs_x25, 10)}"
        )
    if empty:
        print(
            "\nSin datos suficientes (faltan tipos de interés o inflación de varias monedas): "
            + ", ".join(r.name for r in empty)
        )
    print(
        "\nP.real = probabilidad de que el Sharpe supere lo que daría la suerte (Sharpe deflactado);"
        " más del 95 % sería convincente."
    )
    print("Investigación con datos históricos, no una recomendación de inversión.")


def positions(conn, args):
    m = _market(conn)
    if not m.dates:
        return 1
    wanted = args.strategy.lower()
    match = [s for s in catalog.CATALOG if s.name.lower() == wanted] or [
        s for s in catalog.CATALOG if wanted in s.name.lower()
    ]
    if len(match) != 1:
        names = "\n  ".join(s.name for s in (match or catalog.CATALOG))
        print(f"Indica una sola estrategia. Coincidencias:\n  {names}")
        return 1
    s = match[0]
    w, _, _ = catalog.run(s, m)
    print(f"{s.family} · {s.name} — pesos decididos al cierre de {m.dates[-1]} (se operan al cierre siguiente)")
    for k in sorted(w, key=lambda k: -abs(w[k][-1])):
        x = w[k][-1]
        side = "largo" if x > 0 else ("corto" if x < 0 else "-")
        print(f"  {k:8s} {x:>8.1%}  {side}")


def run_lab_hourly(conn, args):
    m = hourly.load_hourly_market(conn)
    if not m.hours:
        print("No hay velas de 1 hora: ejecuta fx-backfill-hourly.")
        return 1
    daily = load_market(conn)
    trials = []
    if daily.dates:  # las 38 estrategias diarias cuentan en el listón de la suerte
        trials = [s for s in (lab._daily_sharpe(r.rets) for r in lab.evaluate(daily)) if s is not None]
    rows = hourly.evaluate_hourly(m, trials, args.capital)
    days = sorted({h[:10] for h in m.hours})
    print(f"Datos por horas: {m.hours[0]} -> {m.hours[-1]} UTC · {len(m.pairs)} pares · {len(m.hours)} horas")
    n = len(trials) + len(hourly.STRATEGIES)
    print(f"Elección hasta {days[len(days) // 2]} y validación después. Listón con {n} pruebas de forex.")
    print("Costes IB: medio spread real + 0,2 pb (mínimo 2 USD por orden) + 1,5 pb si la orden < 25.000 USD.")
    print("P.real: listón de la suerte con los Sharpe sin costes de todas las pruebas (igual en los 3 escenarios).")
    for scen, _ in hourly.scenarios(m, args.capital):
        print(f"\n== {scen}")
        print(
            f"{'':52}{'Anual':>8}{'Vol.':>7}{'Sharpe':>8}{'CaídaMáx':>10}{'Sh antes':>9}{'Sh desp.':>9}"
            f"{'P.real':>8}{'Órd./año':>10}{'Coste/año':>10}{'5.000 €':>10}"
        )
        for r in sorted((x for x in rows if x.scenario == scen), key=lambda x: -(x.sharpe or -9)):
            prob = f"{r.prob_real:>8.0%}" if r.prob_real is not None else f"{'-':>8}"
            print(
                f"{(r.family + ' · ' + r.name)[:52]:52}{_pct(r.cagr)}{r.vol:>7.1%}{_num(r.sharpe)}{_pct(r.mdd, 10)}"
                f"{_num(r.sharpe_in, 9)}{_num(r.sharpe_out, 9)}{prob}{r.orders_year:>10,.0f}"
                f"{r.cost_year:>10.1%}{r.final_5000:>10,.0f}"
            )
    print("\nRentabilidades sobre el capital total, sin apalancar (25.000 USD por par = 225.000 USD en 9 pares).")
    print("Investigación con datos históricos, no una recomendación de inversión.")
    return 0
