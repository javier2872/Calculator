"""Comandos de datos: composición del índice, precios de IB, referencia (SPY) y cobertura."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

from trading_core.sources import IBKRSource
from trading_core.sources.http import get_text

from .. import config, storage, universe


def register(sub) -> dict:
    sub.add_parser("init-db")
    p = sub.add_parser("load-universe", help="composición histórica del S&P 500")
    p.add_argument("--file", help="CSV local (ticker,start_date,end_date); sin él se descarga de GitHub")
    for name in ("prices-backfill", "prices-update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--ticker")
    p = sub.add_parser("benchmark-backfill")
    p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
    sub.add_parser("status")
    p = sub.add_parser("find-symbol")
    p.add_argument("text")
    p = sub.add_parser("set-symbol")
    p.add_argument("--ticker", required=True)
    p.add_argument("--ib-symbol", required=True)
    return {
        "init-db": init_db,
        "load-universe": load_universe,
        "prices-backfill": prices_ib,
        "prices-update": prices_ib,
        "benchmark-backfill": benchmark_ib,
        "status": status,
        "find-symbol": find_symbol,
        "set-symbol": set_symbol,
    }


def _ibkr() -> IBKRSource:
    return IBKRSource(
        config.IB_HOST,
        config.IB_PORT,
        config.IB_CLIENT_ID,
        "",  # sin bolsa principal: IB elige (SMART)
        pacing_seconds=config.PACING_SECONDS,
        currency=config.IB_CURRENCY,
        adjusted_only=True,
    )


def init_db(conn, args):
    print(f"Base de datos lista: {config.DB_PATH}")


def load_universe(conn, args):
    text = Path(args.file).read_text(encoding="utf-8") if args.file else get_text(config.CONSTITUENTS_URL)
    periods = universe.parse_constituents(text)
    ids = {}
    for p in periods:
        if p.ticker not in ids:
            ids[p.ticker] = storage.upsert_instrument(conn, p.ticker, universe.ib_symbol(p.ticker))
    n = storage.replace_membership(conn, [(ids[p.ticker], p.start, p.end) for p in periods], config.CONSTITUENTS_SOURCE)
    since = [p for p in periods if p.end is None or p.end >= config.MEMBERS_SINCE]
    current = {p.ticker for p in periods if p.end is None}
    last = max(p.start for p in periods)
    print(f"{len(ids)} valores y {n} periodos en el índice (fuente: {args.file or config.CONSTITUENTS_SOURCE}).")
    print(
        f"Actuales: {len(current)}. En el índice en algún momento desde {config.MEMBERS_SINCE}: "
        f"{len({p.ticker for p in since})}. Último cambio registrado: {last}."
    )


def collect(conn, source, years: int, ticker: str | None = None, incremental: bool = False) -> dict:
    """Descarga los valores que estuvieron en el índice desde MEMBERS_SINCE. Uno que falla no para al resto."""
    today = date.today()
    rows = storage.instrument_rows(conn, ticker, config.MEMBERS_SINCE)
    summary = {"ok": 0, "error": 0, "skipped": 0, "rows": 0}
    for k, r in enumerate(rows, 1):
        started = storage.utc_now()
        try:
            start = today - timedelta(days=int(365.25 * years))
            if incremental:
                last = storage.last_price_date(conn, r["id"], source.name)
                if last:
                    start = date.fromisoformat(last) - timedelta(days=config.UPDATE_OVERLAP_DAYS)
            if start > today:
                summary["skipped"] += 1
                continue
            n = storage.upsert_prices(conn, r["id"], source.fetch_daily(r["ib_symbol"], start, today), source.name)
            storage.log_fetch(conn, r["ticker"], source.name, started, n, "ok")
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {k:>4}/{len(rows)} {r['ticker']:7s} {n} sesiones")
        except Exception as exc:  # noqa: BLE001 - un valor que falla no detiene al resto
            storage.log_fetch(conn, r["ticker"], source.name, started, 0, "error", str(exc))
            summary["error"] += 1
            print(f"[error] {k:>4}/{len(rows)} {r['ticker']:7s} {exc}", file=sys.stderr)
    return summary


def prices_ib(conn, args):
    rows = storage.instrument_rows(conn, args.ticker, config.MEMBERS_SINCE)
    if not rows:
        print("No hay valores: ejecuta antes load-universe (o revisa el ticker).")
        return 1
    if args.cmd == "prices-backfill":
        minutes = len(rows) * config.PACING_SECONDS / 60
        print(f"{len(rows)} valores × 1 petición: unos {minutes:.0f} minutos (límites de IB). Los que ya no cotizan")
        print("darán error: es lo esperable y no detiene la descarga.")
    with _ibkr() as source:
        summary = collect(conn, source, args.years, args.ticker, incremental=(args.cmd == "prices-update"))
    print(summary)
    return 0  # los errores de valores que ya no cotizan son normales; status muestra la cobertura


def benchmark_ib(conn, args):
    today = date.today()
    start = today - timedelta(days=int(365.25 * args.years))
    with _ibkr() as source:
        rows = source.fetch_daily(config.BENCHMARK, start, today)
        n = storage.upsert_benchmark(conn, config.BENCHMARK, rows, source.name)
    print(f"{config.BENCHMARK}: {n} sesiones")


def status(conn, args):
    n_inst = conn.execute("SELECT COUNT(*) FROM instruments").fetchone()[0]
    if not n_inst:
        print("Base vacía: ejecuta load-universe.")
        return 0
    span = conn.execute("SELECT MIN(date), MAX(date), COUNT(*) FROM prices_daily").fetchone()
    bench = conn.execute(
        "SELECT MIN(date), MAX(date), COUNT(*) FROM benchmark_daily WHERE symbol = ?", (config.BENCHMARK,)
    ).fetchone()
    print(f"Valores en la composición: {n_inst}. Precios: {span[2]} filas, {span[0] or '-'} → {span[1] or '-'}.")
    print(f"Referencia {config.BENCHMARK}: {bench[2]} sesiones, {bench[0] or '-'} → {bench[1] or '-'}.")
    cov = universe.coverage(conn, config.MEMBERS_SINCE)
    pct = cov.member_days_priced / cov.member_days if cov.member_days else 0.0
    print(
        f"\nCobertura desde {config.MEMBERS_SINCE}: {cov.with_prices} de {cov.tickers} valores con precios; "
        f"{pct:.1%} de los días-valor dentro del índice tienen precio."
    )
    if not cov.with_prices:
        print("Aún no hay precios: ejecuta prices-backfill (primero con --ticker AAPL para probar).")
        return 0
    print(f"Salieron del índice y no tienen precios (lo esperable si ya no cotizan): {cov.former_without}.")
    if cov.current_without:
        print(
            f"Siguen en el índice y NO tienen precios ({len(cov.current_without)}; revisar con find-symbol "
            f"y set-symbol): {_short(cov.current_without)}"
        )
    if cov.suspicious:
        print(
            f"Sospechosos ({len(cov.suspicious)}): sus precios empiezan después de salir del índice, quizá otra "
            f"empresa con el mismo ticker; no se usarán fuera de su periodo: {_short(cov.suspicious)}"
        )
    return 0


def _short(items: list[str], n: int = 30) -> str:
    return ", ".join(items[:n]) + (f" … y {len(items) - n} más" if len(items) > n else "")


def find_symbol(conn, args):
    with _ibkr() as source:
        found = source.search_symbols(args.text)
    for f in found:
        print(f"{f['symbol']:10s} {f['primary_exchange']:10s} {f['currency']:4s} {f['name']}")
    if not found:
        print("Sin resultados.")


def set_symbol(conn, args):
    cur = conn.execute("UPDATE instruments SET ib_symbol = ? WHERE ticker = ?", (args.ib_symbol, args.ticker.upper()))
    conn.commit()
    if not cur.rowcount:
        print(f"No existe el ticker {args.ticker}.")
        return 1
    print(f"{args.ticker.upper()}: símbolo de IB = {args.ib_symbol}")
