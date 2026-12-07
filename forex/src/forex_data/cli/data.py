"""Comandos de datos: base de datos, referencias, precios (IB o CSV) y series macro (FRED o CSV)."""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, timezone

from trading_core.sources import IBKRFxSource, fetch_fred, load_csv_rows, load_macro_csv

from .. import config, storage


def register(sub) -> dict:
    sub.add_parser("init-db")
    p = sub.add_parser("load-reference")
    p.add_argument("--currencies", default=str(config.CURRENCIES_CSV))
    p.add_argument("--pairs", default=str(config.PAIRS_CSV))
    for name in ("fx-backfill", "fx-update"):
        p = sub.add_parser(name)
        p.add_argument("--years", type=int, default=config.HISTORY_YEARS)
        p.add_argument("--pair")
    for name in ("fx-backfill-hourly", "fx-update-hourly"):
        p = sub.add_parser(name, help="velas de 1 hora desde IB (con spread)")
        p.add_argument("--years", type=int, default=config.HOURLY_YEARS)
        p.add_argument("--pair")
    p = sub.add_parser("import-fx-csv")
    p.add_argument("--pair", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--source", default="csv")
    p = sub.add_parser("macro-update")
    p.add_argument("--code")
    p = sub.add_parser("import-macro-csv")
    p.add_argument("--code", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--source", default="csv")
    sub.add_parser("status")
    return {
        "init-db": init_db,
        "load-reference": load_reference,
        "fx-backfill": fx_ib,
        "fx-update": fx_ib,
        "fx-backfill-hourly": fx_ib_hourly,
        "fx-update-hourly": fx_ib_hourly,
        "import-fx-csv": import_fx_csv,
        "macro-update": macro_update,
        "import-macro-csv": import_macro_csv,
        "status": status,
    }


def init_db(conn, args):
    print(f"Base de datos lista: {config.DB_PATH}")


def load_reference(conn, args):
    n_cur, n_pairs = storage.load_reference(conn, args.currencies, args.pairs)
    print(f"{n_cur} monedas y {n_pairs} pares cargados")


def collect_fx(conn, source, years: int, pair: str | None = None, incremental: bool = False) -> dict:
    """Descarga los pares desde `source`. Un par que falla no detiene al resto."""
    today = date.today()
    summary = {"ok": 0, "error": 0, "skipped": 0, "rows": 0}
    for p in storage.pair_rows(conn, pair):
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
            n = storage.upsert_fx(conn, p["id"], source.fetch_daily(p["pair"], start, today), source.name)
            storage.log_fetch(conn, p["pair"], source.name, started, n, "ok")
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {p['pair']:7s} {n} filas")
        except Exception as exc:  # noqa: BLE001 - un par que falla no detiene al resto
            storage.log_fetch(conn, p["pair"], source.name, started, 0, "error", str(exc))
            summary["error"] += 1
            print(f"[error] {p['pair']:7s} {exc}", file=sys.stderr)
    return summary


def fx_ib(conn, args):
    source = IBKRFxSource(
        config.IB_HOST,
        config.IB_PORT,
        config.IB_CLIENT_ID,
        "IDEALPRO",
        pacing_seconds=config.PACING_SECONDS,
        chunk_years=config.CHUNK_YEARS,
    )
    with source:
        summary = collect_fx(conn, source, args.years, args.pair, incremental=(args.cmd == "fx-update"))
    print(summary)
    return 1 if summary["error"] else 0


def collect_fx_hourly(conn, source, years: int, pair: str | None = None, incremental: bool = False) -> dict:
    """Velas de 1 hora de cada par. Un par que falla no detiene al resto. En incremental, desde la última hora
    guardada menos un día de solape."""
    now = datetime.now(timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    summary = {"ok": 0, "error": 0, "skipped": 0, "rows": 0}
    for p in storage.pair_rows(conn, pair):
        started = storage.utc_now()
        tag = f"{source.name}_1h"
        try:
            start = now - timedelta(days=int(365.25 * years))
            if incremental:
                last = storage.last_fx_ts(conn, p["id"], source.name)
                if last:
                    start = datetime.fromisoformat(last) - timedelta(days=1)
            if start >= now:
                summary["skipped"] += 1
                continue
            rows = source.fetch_hourly(p["pair"], start, now, chunk_days=config.HOURLY_CHUNK_DAYS)
            n = storage.upsert_fx_hourly(conn, p["id"], rows, source.name)
            storage.log_fetch(conn, p["pair"], tag, started, n, "ok")
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {p['pair']:7s} {n} horas")
        except Exception as exc:  # noqa: BLE001 - un par que falla no detiene al resto
            storage.log_fetch(conn, p["pair"], tag, started, 0, "error", str(exc))
            summary["error"] += 1
            print(f"[error] {p['pair']:7s} {exc}", file=sys.stderr)
    return summary


def fx_ib_hourly(conn, args):
    pairs = storage.pair_rows(conn, args.pair)
    chunks = -(-int(365.25 * args.years) // config.HOURLY_CHUNK_DAYS)
    if args.cmd == "fx-backfill-hourly":
        minutes = len(pairs) * chunks * 2 * config.PACING_SECONDS / 60
        print(f"{len(pairs)} pares × {chunks} tramos × 2 peticiones: unos {minutes:.0f} minutos (límites de IB).")
    source = IBKRFxSource(
        config.IB_HOST,
        config.IB_PORT,
        config.IB_CLIENT_ID,
        "IDEALPRO",
        pacing_seconds=config.PACING_SECONDS,
        chunk_years=config.CHUNK_YEARS,
    )
    with source:
        summary = collect_fx_hourly(conn, source, args.years, args.pair, incremental=(args.cmd == "fx-update-hourly"))
    print(summary)
    return 1 if summary["error"] else 0


def import_fx_csv(conn, args):
    p = storage.pair_rows(conn, args.pair)[0]
    n = storage.upsert_fx(conn, p["id"], load_csv_rows(args.file), args.source)
    storage.log_fetch(conn, p["pair"], args.source, storage.utc_now(), n, "ok", "csv")
    print(f"{n} filas importadas para {p['pair']} desde {args.file}")


def collect_macro(conn, fetcher, code: str | None = None) -> dict:
    """Actualiza las series con proveedor FRED. Una serie que falla no detiene al resto."""
    summary = {"ok": 0, "error": 0, "rows": 0}
    for s in storage.series_rows(conn, code):
        if s["provider"] != "fred" or not s["provider_id"]:
            continue
        started = storage.utc_now()
        try:
            n = storage.upsert_macro_obs(conn, s["id"], fetcher(s["provider_id"]), "fred")
            storage.log_fetch(conn, s["code"], "fred", started, n, "ok")
            summary["ok"] += 1
            summary["rows"] += n
            print(f"[ok]    {s['code']:10s} {s['provider_id']:22s} {n} observaciones")
        except Exception as exc:  # noqa: BLE001
            storage.log_fetch(conn, s["code"], "fred", started, 0, "error", str(exc))
            summary["error"] += 1
            print(f"[error] {s['code']:10s} {s['provider_id']:22s} {exc}", file=sys.stderr)
    return summary


def macro_update(conn, args):
    summary = collect_macro(conn, fetch_fred, args.code)
    print(summary)
    return 1 if summary["error"] else 0


def import_macro_csv(conn, args):
    rows = storage.series_rows(conn, args.code)
    if not rows:
        raise SystemExit(f"Serie no encontrada: {args.code} (¿has ejecutado load-reference?)")
    n = storage.upsert_macro_obs(conn, rows[0]["id"], load_macro_csv(args.file), args.source)
    print(f"{n} observaciones importadas en {args.code}")


def status(conn, args):
    print(f"{'Par':8s} {'Sesiones':>9s} {'Desde':>11s} {'Hasta':>11s}")
    for r in conn.execute(
        """SELECT p.pair, COUNT(d.date) n, MIN(d.date) a, MAX(d.date) b FROM fx_pairs p
           LEFT JOIN fx_daily d ON d.pair_id = p.id GROUP BY p.pair ORDER BY p.pair"""
    ):
        print(f"{r['pair']:8s} {r['n']:9d} {r['a'] or '-':>11s} {r['b'] or '-':>11s}")
    hourly = conn.execute(
        """SELECT p.pair, COUNT(h.ts) n, MIN(h.ts) a, MAX(h.ts) b, AVG(h.spread / h.close) * 1e4 s
           FROM fx_pairs p JOIN fx_hourly h ON h.pair_id = p.id GROUP BY p.pair ORDER BY p.pair"""
    ).fetchall()
    if hourly:
        print(f"\n{'Par':8s} {'Horas':>9s} {'Desde':>17s} {'Hasta':>17s} {'Spread medio':>13s}")
        for r in hourly:
            spread = f"{r['s']:.2f} pb" if r["s"] is not None else "-"
            print(f"{r['pair']:8s} {r['n']:9d} {r['a']:>17s} {r['b']:>17s} {spread:>13s}")
    print(f"\n{'Serie':10s} {'FRED':22s} {'Datos':>6s} {'Último':>11s}")
    for r in conn.execute(
        """SELECT s.code, s.provider_id, COUNT(o.date) n, MAX(o.date) b FROM macro_series s
           LEFT JOIN macro_observations o ON o.series_id = s.id GROUP BY s.code ORDER BY s.code"""
    ):
        print(f"{r['code']:10s} {r['provider_id'] or '-':22s} {r['n']:6d} {r['b'] or '-':>11s}")
