"""Recolector de datos diarios del Ibex 35.

Uso:
    ibex-data init-db
    ibex-data load-universe [--csv ibex_universe.csv] [--as-of 2026-11-29]
    ibex-data backfill [--years 10] [--ticker SAN]      # descarga completa
    ibex-data update   [--ticker SAN]                   # incremental
    ibex-data import-csv --ticker SAN --file san.csv --source otra_fuente
    ibex-data quality
    ibex-data load-fx [--csv fx_pairs.csv]               # EURUSD, EURGBP, EURJPY, EURCNH
    ibex-data fx-backfill [--years 10] [--pair EURUSD]
    ibex-data fx-update   [--pair EURUSD]
    ibex-data fx-quality
    ibex-data load-macro [--csv macro_series.csv]
    ibex-data macro-update [--code ECB_DFR]              # series con provider=fred o metalcharts
    ibex-data import-macro-csv --code BOE_BANK_RATE --file boe.csv   # date,value
    ibex-data import-meetings --file reuniones.csv       # bank,meeting_date
    ibex-data next-meetings
    ibex-data status                                               # resumen de lo que hay en la base
    ibex-data quality [--all]                                      # solo las incidencias abiertas (--all: todas)
    ibex-data review-issue --ticker GRF --date 2024-01-09 --status real_event [--check big_jump] [--note "..."]
    ibex-data import-reviews [--file data/reference/quality_reviews.csv]
    ibex-data yahoo-backfill [--years 10] [--ticker SAN]           # segunda fuente (Yahoo Finance)
    ibex-data yahoo-update   [--ticker SAN]
    ibex-data compare-sources --ticker SAN                         # IB frente a Yahoo, por año
    ibex-data build-best [--ticker IAG]                            # serie consolidada (IB + huecos de Yahoo)
    ibex-data run-strategy [--ticker SAN] [--from 2018-01-01]      # indicadores y señales de la estrategia A
    ibex-data evaluate-signals                                     # resultados a 5/20/60 sesiones y operaciones
    ibex-data signals-report                                       # informe (provisional, ver README)
    ibex-data benchmark-backfill [--years 10]                      # ^IBEX desde Yahoo, como referencia
    ibex-data run-strategy-b                                       # estrategia B: momentum + filtro Ibex + control de volatilidad
    ibex-data strategy-b-report [--from 2018-01-01]                # informe de la estrategia B frente a comprar y mantener
    ibex-data strategy-b-now                                       # qué cartera toca tener ahora (para paper trading)
    ibex-data find-symbol sabadell                                 # busca el símbolo en IB (Gateway abierto)
"""
from __future__ import annotations

import argparse
import statistics
import sys
from datetime import date, timedelta
from typing import Optional

from . import config
from . import storage
from .sources import (IBKRFxSource, IBKRSource, YahooSource, fetch_fred, fetch_metalcharts,
                      load_csv_rows, load_macro_csv)


def _instruments(conn, ticker: Optional[str]):
    if ticker:
        rows = conn.execute("SELECT * FROM instruments WHERE ticker = ?", (ticker,)).fetchall()
        if not rows:
            raise SystemExit(f"Ticker no encontrado en el universo: {ticker}")
        return rows
    return conn.execute("SELECT * FROM instruments ORDER BY ticker").fetchall()


def collect(conn, source, years: int, ticker: Optional[str] = None,
            incremental: bool = False, symbol_for=None) -> dict:
    """Descarga datos de `source` y los guarda. Un fallo no detiene al resto."""
    today = date.today()
    summary = {"ok": 0, "error": 0, "skipped": 0, "rows": 0}
    for inst in _instruments(conn, ticker):
        started = storage.utc_now()
        try:
            start = today - timedelta(days=int(365.25 * years))
            if incremental:
                last = storage.last_date(conn, inst["id"], source.name)
                if last:
                    start = date.fromisoformat(last) - timedelta(days=config.UPDATE_OVERLAP_DAYS)
            if start > today:
                summary["skipped"] += 1
                continue
            symbol = symbol_for(inst) if symbol_for else (inst["ib_symbol"] or inst["ticker"])
            rows = source.fetch_daily(symbol, start, today)
            n = storage.upsert_prices(conn, inst["id"], rows, source.name, source.volume_scope)
            storage.log_fetch(conn, inst["id"], source.name, started, n, "ok")
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {inst['ticker']:6s} {n} filas")
        except Exception as exc:  # noqa: BLE001 - queremos seguir con el resto
            storage.log_fetch(conn, inst["id"], source.name, started, 0, "error", str(exc))
            summary["error"] += 1
            print(f"[error] {inst['ticker']:6s} {exc}", file=sys.stderr)
    return summary


def _fx_pairs(conn, pair: Optional[str]):
    if pair:
        rows = conn.execute("SELECT * FROM fx_pairs WHERE pair = ?", (pair,)).fetchall()
        if not rows:
            raise SystemExit(f"Par no encontrado: {pair} (¿has ejecutado load-fx?)")
        return rows
    return conn.execute("SELECT * FROM fx_pairs ORDER BY pair").fetchall()


def collect_fx(conn, source, years: int, pair: Optional[str] = None,
               incremental: bool = False) -> dict:
    """Igual que `collect`, para divisas. Un par que falla no detiene al resto."""
    today = date.today()
    summary = {"ok": 0, "error": 0, "skipped": 0, "rows": 0}
    for p in _fx_pairs(conn, pair):
        started = storage.utc_now()
        try:
            start = today - timedelta(days=int(365.25 * years))
            if incremental:
                last = storage.last_fx_date(conn, p["id"], source.name)
                if last:
                    start = date.fromisoformat(last) - timedelta(days=config.UPDATE_OVERLAP_DAYS)
            if start > today:
                summary["skipped"] += 1
                continue
            rows = source.fetch_daily(p["pair"], start, today)
            n = storage.upsert_fx(conn, p["id"], rows, source.name)
            storage.log_fx_fetch(conn, p["id"], source.name, started, n, "ok")
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {p['pair']:7s} {n} filas")
        except Exception as exc:  # noqa: BLE001
            storage.log_fx_fetch(conn, p["id"], source.name, started, 0, "error", str(exc))
            summary["error"] += 1
            print(f"[error] {p['pair']:7s} {exc}", file=sys.stderr)
    return summary


def collect_macro(conn, fetcher, code: Optional[str] = None, provider: str = "fred") -> dict:
    """Actualiza las series de un proveedor (fred, metalcharts). `fetcher(provider_id)` -> [(fecha, valor)]."""
    summary = {"ok": 0, "error": 0, "rows": 0}
    q = "SELECT * FROM macro_series WHERE provider = ?" + (" AND code = ?" if code else "")
    for s in conn.execute(q, (provider, code) if code else (provider,)).fetchall():
        started = storage.utc_now()
        try:
            if not s["provider_id"]:
                raise ValueError("serie sin provider_id")
            n = storage.upsert_macro_obs(conn, s["id"], fetcher(s["provider_id"]), provider)
            storage.log_fetch(conn, None, provider, started, n, "ok", s["code"])
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {s['code']:16s} {n} observaciones")
        except Exception as exc:  # noqa: BLE001
            storage.log_fetch(conn, None, provider, started, 0, "error", f"{s['code']}: {exc}")
            summary["error"] += 1
            print(f"[error] {s['code']:16s} {exc}", file=sys.stderr)
    return summary


def _pct(v, width=8):
    return f"{v:>{width}.1%}" if v is not None else f"{'-':>{width}}"


def _print_report(r: dict, cfg: dict) -> None:
    print(f"Estrategia {cfg['name']} v{cfg['version']}  —  RESULTADO PROVISIONAL")
    print("Sin composición histórica del Ibex (sesgo de supervivencia) y sin las empresas que salieron del índice.")
    if not r["n_trades"]:
        print("No hay operaciones. Ejecuta antes run-strategy y evaluate-signals.")
        return
    print(f"Operaciones: {r['n_trades']} (abiertas: {r['open_trades']})  |  acierto: {r['win_rate']:.1%}  |  "
          f"media neta: {r['mean_net']:.2%}  |  mediana neta: {r['median_net']:.2%}  |  "
          f"duración media: {r['mean_holding_days']:.0f} sesiones")
    print(f"Costes incluidos: {config.COST_PER_SIDE:.2%} por lado. Periodo de las operaciones: "
          f"{r['first_entry']} -> {r['last_exit']}")
    print("\nResultado de las señales (rentabilidad bruta media tras la señal, entrando en la apertura siguiente):")
    for sig, o in r["outcomes"].items():
        print(f"  {sig:4s} n={o['n']:5d}   5 ses: {_pct(o.get('ret_5'))}   20 ses: {_pct(o.get('ret_20'))}   "
              f"60 ses: {_pct(o.get('ret_60'))}")
    print("  (Tras una venta, lo bueno es que el precio caiga: valores negativos.)")
    rows = r["per_instrument"]
    print(f"\n{'Valor':6s} {'Ops':>4s} {'Estrategia':>11s} {'Comprar y mantener':>19s} {'Tiempo en mercado':>18s}")
    for x in rows:
        print(f"{x['ticker']:6s} {x['trades']:4d} {_pct(x['strategy_return'], 11)} {_pct(x['buy_hold_return'], 19)} "
              f"{_pct(x['time_in_market'], 18)}")
    strat = [x["strategy_return"] for x in rows]
    bh = [x["buy_hold_return"] for x in rows if x["buy_hold_return"] is not None]
    print(f"\nMedia por valor: estrategia {statistics.mean(strat):.1%} | comprar y mantener "
          f"{statistics.mean(bh):.1%}" if bh else "")
    wins = sum(1 for x in rows if x["buy_hold_return"] is not None and x["strategy_return"] > x["buy_hold_return"])
    print(f"Valores en los que la estrategia supera a comprar y mantener: {wins} de {len(rows)}")
    if "benchmark_return" in r:
        print(f"Referencia {config.BENCHMARK_SYMBOL} (índice de precio) desde la primera entrada: "
              f"{r['benchmark_return']:.1%}")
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
        s = portfolio.stats(r[t0:])
        covid = portfolio.window_return(dates, r, "2020-02-19", "2020-03-16")
        inv = f"{sum(expo[t0:]) / len(expo[t0:]):>11.0%}" if expo else f"{'100%':>11}"
        print(f"{label:24}{_pct(s['cagr'])}{s['sharpe'] or 0:8.2f}{_pct(s['mdd'], 11)}{_pct(covid)}{inv}")
    print("\nPor año:")
    for y in sorted({d[:4] for d in dates[t0:]}):
        b = portfolio.window_return(dates, res.ret, f"{y}-01-01", f"{y}-12-31")
        h = portfolio.window_return(dates, bh, f"{y}-01-01", f"{y}-12-31")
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
    print(f"\nProvisional (si el mes acabara hoy): el Ibex a partes iguales está {state} de su media de "
          f"{p['market_sma']} sesiones.")
    print("Ranking provisional: " + ", ".join(f"{m.tickers[k]} {mom:.0%}" for k, mom in res.ranking_now[:p["top_n"]]))
    print("La próxima decisión se toma al cierre del último día del mes y se opera al cierre del día siguiente.")


def _ibkr() -> IBKRSource:
    return IBKRSource(
        config.IB_HOST, config.IB_PORT, config.IB_CLIENT_ID, config.IB_PRIMARY_EXCHANGE,
        pacing_seconds=config.PACING_SECONDS, chunk_years=config.CHUNK_YEARS,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    p = sub.add_parser("load-universe")
    p.add_argument("--csv", default=str(config.UNIVERSE_CSV))
    p.add_argument("--as-of", default=None)
    p = sub.add_parser("backfill")
    p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
    p.add_argument("--ticker")
    p = sub.add_parser("update")
    p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
    p.add_argument("--ticker")
    p = sub.add_parser("import-csv")
    p.add_argument("--ticker", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--volume-scope", default="unknown")
    p = sub.add_parser("quality")
    p.add_argument("--all", action="store_true", help="incluir también las incidencias ya revisadas")
    p = sub.add_parser("review-issue")
    p.add_argument("--ticker", required=True)
    p.add_argument("--date", required=True)
    p.add_argument("--check")
    p.add_argument("--status", required=True, choices=storage.ISSUE_STATUSES)
    p.add_argument("--note")
    p = sub.add_parser("import-reviews")
    p.add_argument("--file", default=str(config.QUALITY_REVIEWS_CSV))
    p = sub.add_parser("load-fx")
    p.add_argument("--csv", default=str(config.FX_PAIRS_CSV))
    for name in ("fx-backfill", "fx-update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--pair")
    sub.add_parser("fx-quality")
    p = sub.add_parser("load-macro")
    p.add_argument("--csv", default=str(config.MACRO_SERIES_CSV))
    p = sub.add_parser("macro-update")
    p.add_argument("--code")
    p = sub.add_parser("import-macro-csv")
    p.add_argument("--code", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--source", default="csv")
    p = sub.add_parser("import-meetings")
    p.add_argument("--file", required=True)
    sub.add_parser("next-meetings")
    for name in ("yahoo-backfill", "yahoo-update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--ticker")
    p = sub.add_parser("compare-sources")
    p.add_argument("--ticker", required=True)
    p = sub.add_parser("run-strategy")
    p.add_argument("--ticker")
    p.add_argument("--from", dest="start")
    sub.add_parser("evaluate-signals")
    sub.add_parser("signals-report")
    p = sub.add_parser("benchmark-backfill")
    p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
    sub.add_parser("run-strategy-b")
    p = sub.add_parser("strategy-b-report")
    p.add_argument("--from", dest="start", default="2018-01-01")
    sub.add_parser("strategy-b-now")
    p = sub.add_parser("build-best")
    p.add_argument("--ticker")
    sub.add_parser("status")
    p = sub.add_parser("find-symbol")
    p.add_argument("text")
    args = parser.parse_args(argv)

    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = storage.connect(config.DB_PATH)
    storage.init_db(conn)

    if args.cmd == "init-db":
        print(f"Base de datos lista: {config.DB_PATH}")
    elif args.cmd == "load-universe":
        n = storage.load_universe_csv(conn, args.csv, as_of=args.as_of)
        print(f"{n} instrumentos cargados. Recuerda importar la composición histórica.")
    elif args.cmd in ("backfill", "update"):
        with _ibkr() as source:
            summary = collect(conn, source, args.years, args.ticker,
                              incremental=(args.cmd == "update"))
        print(summary)
        return 1 if summary["error"] else 0
    elif args.cmd == "import-csv":
        inst = _instruments(conn, args.ticker)[0]
        rows = load_csv_rows(args.file)
        n = storage.upsert_prices(conn, inst["id"], rows, args.source, args.volume_scope)
        storage.log_fetch(conn, inst["id"], args.source, storage.utc_now(), n, "ok", "csv")
        print(f"{n} filas importadas para {inst['ticker']} desde {args.file}")
    elif args.cmd == "quality":
        from . import quality

        quality.run_checks(conn, config.MAX_ABS_RETURN, config.SOURCE_TOLERANCE,
                           config.MAX_GAP_BUSINESS_DAYS)
        if args.all:
            rows = conn.execute(
                """SELECT i.ticker, q.date, q.check_name, q.detail, q.status FROM quality_issues q
                   JOIN instruments i ON i.id = q.instrument_id ORDER BY i.ticker, q.date""").fetchall()
            for r in rows:
                print(f"{r['ticker']:6s} {r['date']} {r['check_name']:20s} [{r['status']}] {r['detail']}")
        else:
            for r in storage.open_issues(conn):
                print(f"{r['ticker']:6s} {r['date']} {r['check_name']:20s} {r['detail']}")
        counts = storage.issue_counts(conn)
        print(f"Abiertas: {counts.get('open', 0)}  |  revisadas: "
              f"{sum(n for s, n in counts.items() if s != 'open')}")
    elif args.cmd == "review-issue":
        n = storage.review_issue(conn, args.ticker, args.date, args.status, args.note, args.check)
        print(f"{n} incidencias actualizadas" if n else "No hay ninguna incidencia con esos datos "
              "(ejecuta antes `ibex-data quality`).")
        return 0 if n else 1
    elif args.cmd == "import-reviews":
        applied, missing = storage.load_reviews_csv(conn, args.file)
        print(f"{applied} incidencias marcadas como revisadas")
        for m in missing:
            print(f"  sin incidencia asociada: {m}")
    elif args.cmd == "load-fx":
        print(f"{storage.load_fx_pairs_csv(conn, args.csv)} pares cargados")
    elif args.cmd in ("fx-backfill", "fx-update"):
        fx = IBKRFxSource(config.IB_HOST, config.IB_PORT, config.IB_CLIENT_ID,
                          config.IB_PRIMARY_EXCHANGE, pacing_seconds=config.PACING_SECONDS,
                          chunk_years=config.CHUNK_YEARS)
        with fx as source:
            summary = collect_fx(conn, source, args.years, args.pair,
                                 incremental=(args.cmd == "fx-update"))
        print(summary)
        return 1 if summary["error"] else 0
    elif args.cmd == "fx-quality":
        from . import quality

        issues = quality.run_fx_checks(conn, config.FX_MAX_ABS_RETURN,
                                       config.FX_MAX_GAP_BUSINESS_DAYS)
        for i in issues[:50]:
            print(f"{i.ticker:7s} {i.date} {i.check:18s} {i.detail}")
        print(f"{len(issues)} incidencias (guardadas en fx_quality_issues)")
    elif args.cmd == "load-macro":
        print(f"{storage.load_macro_series_csv(conn, args.csv)} series cargadas")
    elif args.cmd == "macro-update":
        summary = collect_macro(conn, fetch_fred, args.code)
        extra = collect_macro(conn, fetch_metalcharts, args.code, provider="metalcharts")
        summary = {k: summary[k] + extra[k] for k in summary}
        print(summary)
        return 1 if summary["error"] else 0
    elif args.cmd == "import-macro-csv":
        s = conn.execute("SELECT id FROM macro_series WHERE code = ?", (args.code,)).fetchone()
        if not s:
            raise SystemExit(f"Serie no encontrada: {args.code} (¿has ejecutado load-macro?)")
        n = storage.upsert_macro_obs(conn, s["id"], load_macro_csv(args.file), args.source)
        print(f"{n} observaciones importadas en {args.code}")
    elif args.cmd == "import-meetings":
        print(f"{storage.load_cb_meetings_csv(conn, args.file)} reuniones importadas")
    elif args.cmd in ("yahoo-backfill", "yahoo-update"):
        with YahooSource(pause_seconds=config.YAHOO_PAUSE_SECONDS) as source:
            summary = collect(conn, source, args.years, args.ticker,
                              incremental=(args.cmd == "yahoo-update"),
                              symbol_for=lambda inst: config.yahoo_symbol(inst["ticker"]))
        print(summary)
        return 1 if summary["error"] else 0
    elif args.cmd == "compare-sources":
        from . import quality

        rows = quality.compare_sources(conn, args.ticker)
        if not rows:
            print("No hay sesiones comunes entre ibkr y yahoo para ese valor.")
        print(f"{'Año':6s} {'Sesiones':>9s} {'Dif. cierre (mediana)':>22s} {'Volumen IB/Yahoo (mediana)':>28s}")
        for r in rows:
            ratio = f"{r['median_volume_ratio']:.2f}" if r["median_volume_ratio"] is not None else "-"
            print(f"{r['year']:6s} {r['common_sessions']:9d} {r['median_close_diff']:22.3%} {ratio:>28s}")
    elif args.cmd == "run-strategy":
        from . import signals

        print(signals.run_strategy(conn, args.ticker, args.start))
    elif args.cmd == "evaluate-signals":
        from . import evaluation

        cfg = config.STRATEGY_A
        print(evaluation.evaluate(conn, cfg["name"], cfg["version"]))
    elif args.cmd == "signals-report":
        from . import evaluation

        cfg = config.STRATEGY_A
        _print_report(evaluation.report(conn, cfg["name"], cfg["version"]), cfg)
    elif args.cmd in ("run-strategy-b", "strategy-b-report", "strategy-b-now"):
        from . import portfolio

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
    elif args.cmd == "benchmark-backfill":
        today = date.today()
        with YahooSource(pause_seconds=config.YAHOO_PAUSE_SECONDS) as source:
            rows = source.fetch_daily(config.BENCHMARK_SYMBOL,
                                      today - timedelta(days=int(365.25 * args.years)), today)
        conn.executemany(
            "INSERT OR REPLACE INTO benchmark_daily (symbol, date, close, adj_close, source) VALUES (?, ?, ?, ?, 'yahoo')",
            [(config.BENCHMARK_SYMBOL, r["date"].isoformat(), r["close"], r["adj_close"]) for r in rows])
        conn.commit()
        print(f"{len(rows)} filas de {config.BENCHMARK_SYMBOL}")
    elif args.cmd == "build-best":
        from . import consolidate

        summary = consolidate.build_best(conn, args.ticker)
        print(summary)
        for r in conn.execute("SELECT i.ticker, p.date, p.note FROM prices_best p JOIN instruments i "
                              "ON i.id = p.instrument_id WHERE p.note LIKE 'fila rellenada%' "
                              "AND (? IS NULL OR i.ticker = ?) ORDER BY i.ticker, p.date LIMIT 50",
                              (args.ticker, args.ticker)):
            print(f"  rellenada: {r['ticker']} {r['date']}")
    elif args.cmd == "find-symbol":
        with _ibkr() as source:
            results = source.search_symbols(args.text)
        for r in results:
            print(f"{r['symbol']:10s} {r['primary_exchange']:8s} {r['currency']:4s} {r['name']}")
        if not results:
            print("Sin resultados.")
    elif args.cmd == "status":
        for table, label in (("instruments", "Acciones en el universo"),
                             ("prices_daily", "Precios diarios de acciones"),
                             ("prices_best", "Precios consolidados (prices_best)"),
                             ("signals", "Señales registradas"), ("trades", "Operaciones simuladas"),
                             ("fx_pairs", "Pares de divisas"), ("fx_daily", "Precios diarios de divisas"),
                             ("macro_series", "Series macro"), ("macro_observations", "Observaciones macro"),
                             ("cb_meetings", "Reuniones de bancos centrales"),
                             ("quality_issues", "Incidencias de calidad (acciones)"),
                             ("fx_quality_issues", "Incidencias de calidad (divisas)")):
            n = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]  # noqa: S608
            print(f"{label:38s} {n}")
        r = conn.execute("SELECT MIN(date) a, MAX(date) b FROM prices_daily").fetchone()
        if r["a"]:
            print(f"Rango de fechas de precios: {r['a']} -> {r['b']}")
    elif args.cmd == "next-meetings":
        rows = storage.next_meetings(conn, date.today().isoformat())
        for r in rows:
            print(f"{r['bank']:6s} {r['meeting_date']}")
        if not rows:
            print("Sin reuniones futuras: importa el calendario con import-meetings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
