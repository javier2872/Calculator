"""Comandos macro: tipos de interés, materias primas y calendario de bancos centrales."""

from __future__ import annotations

from datetime import date
from functools import partial

from .. import config, storage
from ..sources import fetch_fred, fetch_metalcharts, load_macro_csv
from .collect import collect_macro


def register(sub) -> dict:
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
    return {
        "load-macro": load_macro,
        "macro-update": macro_update,
        "import-macro-csv": import_macro_csv,
        "import-meetings": import_meetings,
        "next-meetings": next_meetings,
    }


def load_macro(conn, args):
    print(f"{storage.load_macro_series_csv(conn, args.csv)} series cargadas")


def macro_update(conn, args):
    summary = collect_macro(conn, fetch_fred, args.code)
    gold = partial(
        fetch_metalcharts, first_year=config.METALCHARTS_FIRST_YEAR, pause_seconds=config.METALCHARTS_PAUSE_SECONDS
    )
    extra = collect_macro(conn, gold, args.code, provider="metalcharts")
    summary = {k: summary[k] + extra[k] for k in summary}
    print(summary)
    return 1 if summary["error"] else 0


def import_macro_csv(conn, args):
    s = conn.execute("SELECT id FROM macro_series WHERE code = ?", (args.code,)).fetchone()
    if not s:
        raise SystemExit(f"Serie no encontrada: {args.code} (¿has ejecutado load-macro?)")
    n = storage.upsert_macro_obs(conn, s["id"], load_macro_csv(args.file), args.source)
    print(f"{n} observaciones importadas en {args.code}")


def import_meetings(conn, args):
    print(f"{storage.load_cb_meetings_csv(conn, args.file)} reuniones importadas")


def next_meetings(conn, args):
    rows = storage.next_meetings(conn, date.today().isoformat())
    for r in rows:
        print(f"{r['bank']:6s} {r['meeting_date']}")
    if not rows:
        print("Sin reuniones futuras: importa el calendario con import-meetings.")
