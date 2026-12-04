"""Comandos de las estrategias A (MACD + RSI) y B (momentum + filtro Ibex + control de volatilidad)."""

from __future__ import annotations

import statistics

from trading_core import backtest

from .. import config
from .formatting import _pct


def register(sub) -> dict:
    p = sub.add_parser("run-strategy")
    p.add_argument("--ticker")
    p.add_argument("--from", dest="start")
    sub.add_parser("evaluate-signals")
    sub.add_parser("signals-report")
    sub.add_parser("run-strategy-b")
    p = sub.add_parser("strategy-b-report")
    p.add_argument("--from", dest="start", default="2018-01-01")
    sub.add_parser("strategy-b-now")
    p = sub.add_parser("strategy-b-orders", help="acciones a comprar/vender para tener la cartera de la estrategia B")
    p.add_argument(
        "--capital", type=float, required=True, help="valor total de la cuenta en euros (acciones + liquidez)"
    )
    p.add_argument("--holdings", help="CSV con lo que ya tienes: columnas ticker,shares (sin él, cartera vacía)")
    return {
        "run-strategy": run_strategy,
        "evaluate-signals": evaluate_signals,
        "signals-report": signals_report,
        "run-strategy-b": strategy_b,
        "strategy-b-report": strategy_b,
        "strategy-b-now": strategy_b,
        "strategy-b-orders": strategy_b_orders,
    }


def run_strategy(conn, args):
    from ..strategies import signals

    print(signals.run_strategy(conn, args.ticker, args.start))


def evaluate_signals(conn, args):
    from ..strategies import evaluation

    cfg = config.STRATEGY_A
    print(evaluation.evaluate(conn, cfg["name"], cfg["version"]))


def signals_report(conn, args):
    from ..strategies import evaluation

    cfg = config.STRATEGY_A
    _print_report(evaluation.report(conn, cfg["name"], cfg["version"]), cfg)


def strategy_b(conn, args):
    from ..strategies import momentum as portfolio

    cfg = config.STRATEGY_B
    m = portfolio.load_market(conn)
    if not m.dates:
        print("No hay precios en prices_best. Ejecuta antes build-best.")
        return 1
    res = portfolio.run(m, cfg["params"])
    if args.cmd == "run-strategy-b":
        print(portfolio.save(conn, res, cfg["name"], cfg["version"]))
    elif args.cmd == "strategy-b-report":
        _print_report_b(portfolio, res, cfg, args.start)
    else:
        _print_now_b(res, cfg)
    return 0


def strategy_b_orders(conn, args):
    from ..strategies import momentum as portfolio
    from ..strategies import orders

    cfg = config.STRATEGY_B
    m = portfolio.load_market(conn)
    if not m.dates:
        print("No hay precios en prices_best. Ejecuta antes build-best.")
        return 1
    try:
        holdings = orders.read_holdings(args.holdings) if args.holdings else {}
        res = portfolio.run(m, cfg["params"])
        weights = orders.current_targets(res)
        prices, price_dates = orders.last_prices(conn)
        lines = orders.plan_orders(weights, prices, args.capital, holdings)
    except (OSError, ValueError) as e:
        print(f"Error: {e}")
        return 1
    _print_orders(res, cfg, args, weights, lines, price_dates)
    return 0


def _print_orders(res, cfg: dict, args, weights: dict, lines: list, price_dates: dict) -> None:
    last = max(res.targets) if res.targets else "-"
    print(f"Estrategia {cfg['name']} v{cfg['version']}  —  órdenes para un capital de {args.capital:,.0f} €")
    print(f"Última decisión: {last}. Datos hasta {res.dates[-1]}.")
    if not weights:
        print("Objetivo: TODO EN LIQUIDEZ (filtro del Ibex por debajo de su media, o sin decisión todavía).")
    else:
        print(f"Objetivo: {len(weights)} valores; control de volatilidad: invertir el {res.scale[-1]:.0%}.")
    print(f"Cartera actual: {'leída de ' + args.holdings if args.holdings else 'vacía (no se indicó --holdings)'}\n")
    print(f"{'Valor':6} {'Precio':>9} {'Peso':>6} {'Objetivo':>9} {'Tienes':>7}  {'Orden':16} {'Importe':>10}")
    invested = 0.0
    for x in lines:
        order = "-" if x.delta == 0 else f"{'COMPRAR' if x.delta > 0 else 'VENDER'} {abs(x.delta)}"
        price = f"{x.price:9.3f}" if x.price else f"{'sin dato':>9}"
        print(f"{x.ticker:6} {price} {x.weight:6.1%} {x.target:9d} {x.current:7d}  {order:16} {x.amount:10,.2f}")
        invested += x.target * (x.price or 0.0)
    buys = sum(x.amount for x in lines if x.delta > 0)
    sells = sum(x.amount for x in lines if x.delta < 0)
    print(
        f"\nCompras {buys:,.2f} € · ventas {sells:,.2f} € · invertido tras las órdenes {invested:,.2f} € "
        f"({invested / args.capital:.1%}) · liquidez {args.capital - invested:,.2f} €"
    )
    old = sorted({d for t, d in price_dates.items() if t in {x.ticker for x in lines} and d < res.dates[-1]})
    if old:
        print(f"Aviso: algún precio es anterior a {res.dates[-1]} ({', '.join(old)}): revisa los datos de ese valor.")
    small = [x.ticker for x in lines if 0 < x.amount < config.ORDERS_MIN_AMOUNT]
    if small:
        print(
            f"Aviso: órdenes de menos de {config.ORDERS_MIN_AMOUNT:.0f} € ({', '.join(small)}): "
            "la comisión mínima de IB puede pesar mucho más que el 0,1 % del backtest."
        )
    print(
        "Precios: último cierre sin ajustar. Las órdenes se introducen a mano en TWS, al cierre del día siguiente a la"
    )
    print("decisión de fin de mes; este comando no se conecta a IB.")


def _print_report(r: dict, cfg: dict) -> None:
    print(f"Estrategia {cfg['name']} v{cfg['version']}  —  RESULTADO PROVISIONAL")
    print("Sin composición histórica del Ibex (sesgo de supervivencia) y sin las empresas que salieron del índice.")
    if not r["n_trades"]:
        print("No hay operaciones. Ejecuta antes run-strategy y evaluate-signals.")
        return
    print(
        f"Operaciones: {r['n_trades']} (abiertas: {r['open_trades']})  |  acierto: {r['win_rate']:.1%}  |  "
        f"media neta: {r['mean_net']:.2%}  |  mediana neta: {r['median_net']:.2%}  |  "
        f"duración media: {r['mean_holding_days']:.0f} sesiones"
    )
    print(
        f"Costes incluidos: {config.COST_PER_SIDE:.2%} por lado. Periodo de las operaciones: "
        f"{r['first_entry']} -> {r['last_exit']}"
    )
    print("\nResultado de las señales (rentabilidad bruta media tras la señal, entrando en la apertura siguiente):")
    for sig, o in r["outcomes"].items():
        print(
            f"  {sig:4s} n={o['n']:5d}   5 ses: {_pct(o.get('ret_5'))}   20 ses: {_pct(o.get('ret_20'))}   "
            f"60 ses: {_pct(o.get('ret_60'))}"
        )
    print("  (Tras una venta, lo bueno es que el precio caiga: valores negativos.)")
    rows = r["per_instrument"]
    print(f"\n{'Valor':6s} {'Ops':>4s} {'Estrategia':>11s} {'Comprar y mantener':>19s} {'Tiempo en mercado':>18s}")
    for x in rows:
        print(
            f"{x['ticker']:6s} {x['trades']:4d} {_pct(x['strategy_return'], 11)} {_pct(x['buy_hold_return'], 19)} "
            f"{_pct(x['time_in_market'], 18)}"
        )
    strat = [x["strategy_return"] for x in rows]
    bh = [x["buy_hold_return"] for x in rows if x["buy_hold_return"] is not None]
    print(
        f"\nMedia por valor: estrategia {statistics.mean(strat):.1%} | comprar y mantener {statistics.mean(bh):.1%}"
        if bh
        else ""
    )
    wins = sum(1 for x in rows if x["buy_hold_return"] is not None and x["strategy_return"] > x["buy_hold_return"])
    print(f"Valores en los que la estrategia supera a comprar y mantener: {wins} de {len(rows)}")
    if "benchmark_return" in r:
        print(
            f"Referencia {config.BENCHMARK_SYMBOL} (índice de precio) desde la primera entrada: "
            f"{r['benchmark_return']:.1%}"
        )
    else:
        print(f"(Sin referencia {config.BENCHMARK_SYMBOL}: ejecuta benchmark-backfill.)")


def _print_report_b(portfolio, res, cfg: dict, start: str) -> None:
    dates = res.dates
    t0 = next((t for t, d in enumerate(dates) if d >= start), len(dates))
    bh = portfolio.buy_and_hold(res.market)
    print(f"Estrategia {cfg['name']} v{cfg['version']}  —  RESULTADO PROVISIONAL")
    print("Sin composición histórica del Ibex (sesgo de supervivencia, que favorece especialmente al momentum).")
    print(f"Periodo: {dates[t0]} -> {dates[-1]}. Costes {config.COST_PER_SIDE:.2%} por lado.\n")
    print(f"{'':24}{'Anual':>8}{'Sharpe':>8}{'Caída máx':>11}{'Covid':>8}{'Invertido':>11}")
    for label, r, expo in (("Estrategia B", res.ret, res.exposure), ("Comprar y mantener", bh, None)):
        s = backtest.stats(r[t0:])
        covid = backtest.window_return(dates, r, "2020-02-19", "2020-03-16")
        inv = f"{sum(expo[t0:]) / len(expo[t0:]):>11.0%}" if expo else f"{'100%':>11}"
        print(f"{label:24}{_pct(s['cagr'])}{s['sharpe'] or 0:8.2f}{_pct(s['mdd'], 11)}{_pct(covid)}{inv}")
    print("\nPor año:")
    for y in sorted({d[:4] for d in dates[t0:]}):
        b = backtest.window_return(dates, res.ret, f"{y}-01-01", f"{y}-12-31")
        h = backtest.window_return(dates, bh, f"{y}-01-01", f"{y}-12-31")
        print(f"  {y}  estrategia {b:7.1%}   comprar y mantener {h:7.1%}")
    cash = [d for d in res.targets if d >= start and not res.filter_on[dates.index(d)]]
    print(f"\nMeses en liquidez por el filtro del Ibex: {len(cash)} de {sum(1 for d in res.targets if d >= start)}")


def _print_now_b(res, cfg: dict) -> None:
    m, p = res.market, cfg["params"]
    last = max(res.targets) if res.targets else None
    idx, idx_sma = res.index_now
    print(f"Estrategia {cfg['name']} v{cfg['version']}  —  datos hasta {res.dates[-1]}")
    if last is None:
        print("Aún no hay ningún fin de mes con datos suficientes.")
        return
    on = res.filter_on[res.dates.index(last)]
    scale = res.scale[-1]
    print(f"Última decisión: {last} (fin de mes). Filtro del Ibex: {'INVERTIR' if on else 'LIQUIDEZ'}.")
    print(f"Control de volatilidad hoy: invertir el {scale:.0%} de lo previsto.\n")
    if on:
        print(f"{'Puesto':>6}  {'Valor':6} {'Momentum 12-1':>14} {'Peso hoy':>9}")
        for k, w, mom, rk in res.targets[last]:
            print(f"{rk:>6}  {m.tickers[k]:6} {mom:>14.1%} {w * scale:>9.1%}")
        print(f"{'':>6}  {'Liquidez':6} {'':>14} {1 - scale:>9.1%}")
    else:
        print("Este mes toda la cartera está en liquidez.")
    state = "por encima" if idx_sma is not None and idx > idx_sma else "por debajo"
    print(
        f"\nProvisional (si el mes acabara hoy): el Ibex a partes iguales está {state} de su media de "
        f"{p['market_sma']} sesiones."
    )
    print("Ranking provisional: " + ", ".join(f"{m.tickers[k]} {mom:.0%}" for k, mom in res.ranking_now[: p["top_n"]]))
    print("La próxima decisión se toma al cierre del último día del mes y se opera al cierre del día siguiente.")
