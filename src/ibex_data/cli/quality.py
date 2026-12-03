"""Comandos de calidad: incidencias, revisiones y comparación entre fuentes."""
from __future__ import annotations

from .. import config, storage


def register(sub) -> dict:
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
    sub.add_parser("fx-quality")
    p = sub.add_parser("compare-sources")
    p.add_argument("--ticker", required=True)
    return {"quality": quality, "review-issue": review_issue, "import-reviews": import_reviews,
            "fx-quality": fx_quality, "compare-sources": compare_sources}


def quality(conn, args):
    from .. import quality as checks

    checks.run_checks(conn, config.MAX_ABS_RETURN, config.SOURCE_TOLERANCE,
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


def review_issue(conn, args):
    n = storage.review_issue(conn, args.ticker, args.date, args.status, args.note, args.check)
    print(f"{n} incidencias actualizadas" if n else "No hay ninguna incidencia con esos datos "
          "(ejecuta antes `ibex-data quality`).")
    return 0 if n else 1


def import_reviews(conn, args):
    applied, missing = storage.load_reviews_csv(conn, args.file)
    print(f"{applied} incidencias marcadas como revisadas")
    for m in missing:
        print(f"  sin incidencia asociada: {m}")


def fx_quality(conn, args):
    from .. import quality as checks

    issues = checks.run_fx_checks(conn, config.FX_MAX_ABS_RETURN,
                                  config.FX_MAX_GAP_BUSINESS_DAYS)
    for i in issues[:50]:
        print(f"{i.ticker:7s} {i.date} {i.check:18s} {i.detail}")
    print(f"{len(issues)} incidencias (guardadas en fx_quality_issues)")


def compare_sources(conn, args):
    from .. import quality as checks

    rows = checks.compare_sources(conn, args.ticker)
    if not rows:
        print("No hay sesiones comunes entre ibkr y yahoo para ese valor.")
    print(f"{'Año':6s} {'Sesiones':>9s} {'Dif. cierre (mediana)':>22s} {'Volumen IB/Yahoo (mediana)':>28s}")
    for r in rows:
        ratio = f"{r['median_volume_ratio']:.2f}" if r["median_volume_ratio"] is not None else "-"
        print(f"{r['year']:6s} {r['common_sessions']:9d} {r['median_close_diff']:22.3%} {ratio:>28s}")
