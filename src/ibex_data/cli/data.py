"""Comandos de datos: base de datos, universo, descargas de precios y divisas, consolidación."""
from __future__ import annotations

from datetime import date, timedelta

from .. import config, storage
from ..sources import IBKRFxSource, IBKRSource, YahooSource, load_csv_rows
from .collect import _instruments, collect, collect_fx


def _ibkr() -> IBKRSource:
    return IBKRSource(
        config.IB_HOST, config.IB_PORT, config.IB_CLIENT_ID, config.IB_PRIMARY_EXCHANGE,
        pacing_seconds=config.PACING_SECONDS, chunk_years=config.CHUNK_YEARS,
    )


def register(sub) -> dict:
    sub.add_parser("init-db")
    p = sub.add_parser("load-universe")
    p.add_argument("--csv", default=str(config.UNIVERSE_CSV))
    p.add_argument("--as-of", default=None)
    for name in ("backfill", "update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--ticker")
    p = sub.add_parser("import-csv")
    p.add_argument("--ticker", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--source", required=True)
    p.add_argument("--volume-scope", default="unknown")
    p = sub.add_parser("load-fx")
    p.add_argument("--csv", default=str(config.FX_PAIRS_CSV))
    for name in ("fx-backfill", "fx-update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--pair")
    for name in ("yahoo-backfill", "yahoo-update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--ticker")
    p = sub.add_parser("benchmark-backfill")
    p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
    p = sub.add_parser("build-best")
    p.add_argument("--ticker")
    sub.add_parser("status")
    p = sub.add_parser("find-symbol")
    p.add_argument("text")
    return {"init-db": init_db, "load-universe": load_universe, "backfill": prices_ib, "update": prices_ib,
            "import-csv": import_csv, "load-fx": load_fx, "fx-backfill": fx_ib, "fx-update": fx_ib,
            "yahoo-backfill": prices_yahoo, "yahoo-update": prices_yahoo, "benchmark-backfill": benchmark_backfill,
            "build-best": build_best, "status": status, "find-symbol": find_symbol}


def init_db(conn, args):
    print(f"Base de datos lista: {config.DB_PATH}")


def load_universe(conn, args):
    n = storage.load_universe_csv(conn, args.csv, as_of=args.as_of)
    print(f"{n} instrumentos cargados. Recuerda importar la composición histórica.")


def prices_ib(conn, args):
    with _ibkr() as source:
        summary = collect(conn, source, args.years, args.ticker,
                          incremental=(args.cmd == "update"))
    print(summary)
    return 1 if summary["error"] else 0


def import_csv(conn, args):
    inst = _instruments(conn, args.ticker)[0]
    rows = load_csv_rows(args.file)
    n = storage.upsert_prices(conn, inst["id"], rows, args.source, args.volume_scope)
    storage.log_fetch(conn, inst["id"], args.source, storage.utc_now(), n, "ok", "csv")
    print(f"{n} filas importadas para {inst['ticker']} desde {args.file}")


def load_fx(conn, args):
    print(f"{storage.load_fx_pairs_csv(conn, args.csv)} pares cargados")


def fx_ib(conn, args):
    fx = IBKRFxSource(config.IB_HOST, config.IB_PORT, config.IB_CLIENT_ID,
                      config.IB_PRIMARY_EXCHANGE, pacing_seconds=config.PACING_SECONDS,
                      chunk_years=config.CHUNK_YEARS)
    with fx as source:
        summary = collect_fx(conn, source, args.years, args.pair,
                             incremental=(args.cmd == "fx-update"))
    print(summary)
    return 1 if summary["error"] else 0


def prices_yahoo(conn, args):
    with YahooSource(pause_seconds=config.YAHOO_PAUSE_SECONDS) as source:
        summary = collect(conn, source, args.years, args.ticker,
                          incremental=(args.cmd == "yahoo-update"),
                          symbol_for=lambda inst: config.yahoo_symbol(inst["ticker"]))
    print(summary)
    return 1 if summary["error"] else 0


def benchmark_backfill(conn, args):
    today = date.today()
    with YahooSource(pause_seconds=config.YAHOO_PAUSE_SECONDS) as source:
        rows = source.fetch_daily(config.BENCHMARK_SYMBOL,
                                  today - timedelta(days=int(365.25 * args.years)), today)
    conn.executemany(
        "INSERT OR REPLACE INTO benchmark_daily (symbol, date, close, adj_close, source) VALUES (?, ?, ?, ?, 'yahoo')",
        [(config.BENCHMARK_SYMBOL, r["date"].isoformat(), r["close"], r["adj_close"]) for r in rows])
    conn.commit()
    print(f"{len(rows)} filas de {config.BENCHMARK_SYMBOL}")


def build_best(conn, args):
    from .. import consolidate

    summary = consolidate.build_best(conn, args.ticker)
    print(summary)
    for r in conn.execute("SELECT i.ticker, p.date, p.note FROM prices_best p JOIN instruments i "
                          "ON i.id = p.instrument_id WHERE p.note LIKE 'fila rellenada%' "
                          "AND (? IS NULL OR i.ticker = ?) ORDER BY i.ticker, p.date LIMIT 50",
                          (args.ticker, args.ticker)):
        print(f"  rellenada: {r['ticker']} {r['date']}")


def find_symbol(conn, args):
    with _ibkr() as source:
        results = source.search_symbols(args.text)
    for r in results:
        print(f"{r['symbol']:10s} {r['primary_exchange']:8s} {r['currency']:4s} {r['name']}")
    if not results:
        print("Sin resultados.")


STATUS_TABLES = (("instruments", "Acciones en el universo"),
                 ("prices_daily", "Precios diarios de acciones"),
                 ("prices_best", "Precios consolidados (prices_best)"),
                 ("signals", "Señales registradas"), ("trades", "Operaciones simuladas"),
                 ("fx_pairs", "Pares de divisas"), ("fx_daily", "Precios diarios de divisas"),
                 ("macro_series", "Series macro"), ("macro_observations", "Observaciones macro"),
                 ("cb_meetings", "Reuniones de bancos centrales"),
                 ("quality_issues", "Incidencias de calidad (acciones)"),
                 ("fx_quality_issues", "Incidencias de calidad (divisas)"))


def status(conn, args):
    for table, label in STATUS_TABLES:  # nombres fijos de esta tupla, nunca entrada del usuario
        n = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]  # noqa: S608
        print(f"{label:38s} {n}")
    r = conn.execute("SELECT MIN(date) a, MAX(date) b FROM prices_daily").fetchone()
    if r["a"]:
        print(f"Rango de fechas de precios: {r['a']} -> {r['b']}")
