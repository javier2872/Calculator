"""Bucles de descarga: un valor, par o serie que falla no detiene al resto."""

from __future__ import annotations

import sys
from datetime import date, timedelta

from .. import config, storage


def _instruments(conn, ticker: str | None):
    if ticker:
        rows = conn.execute("SELECT * FROM instruments WHERE ticker = ?", (ticker,)).fetchall()
        if not rows:
            raise SystemExit(f"Ticker no encontrado en el universo: {ticker}")
        return rows
    return conn.execute("SELECT * FROM instruments ORDER BY ticker").fetchall()


def collect(conn, source, years: int, ticker: str | None = None, incremental: bool = False, symbol_for=None) -> dict:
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


def _fx_pairs(conn, pair: str | None):
    if pair:
        rows = conn.execute("SELECT * FROM fx_pairs WHERE pair = ?", (pair,)).fetchall()
        if not rows:
            raise SystemExit(f"Par no encontrado: {pair} (¿has ejecutado load-fx?)")
        return rows
    return conn.execute("SELECT * FROM fx_pairs ORDER BY pair").fetchall()


def collect_fx(conn, source, years: int, pair: str | None = None, incremental: bool = False) -> dict:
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


def collect_macro(conn, fetcher, code: str | None = None, provider: str = "fred") -> dict:
    """Actualiza las series de un proveedor (fred, metalcharts). `fetcher(provider_id)` -> [(fecha, valor)]."""
    summary = {"ok": 0, "error": 0, "rows": 0}
    # Fragmentos SQL fijos; proveedor y código van siempre como parámetros.
    q = "SELECT * FROM macro_series WHERE provider = ?" + (" AND code = ?" if code else "")  # noqa: S608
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
