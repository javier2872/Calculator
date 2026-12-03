"""Controles de calidad sobre prices_daily."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from . import storage


@dataclass
class Issue:
    instrument_id: int
    ticker: str
    date: str
    check: str
    source: str
    detail: str


def _weekdays_between(a: date, b: date) -> int:
    """Días laborables estrictamente entre a y b."""
    n, d = 0, a + timedelta(days=1)
    while d < b:
        if d.weekday() < 5:
            n += 1
        d += timedelta(days=1)
    return n


def _calendar():
    """Calendario oficial de Madrid (XMAD) si está instalado pandas_market_calendars."""
    try:
        import pandas_market_calendars as mcal

        return mcal.get_calendar("XMAD")
    except Exception:  # noqa: BLE001 - es opcional
        return None


def check_ohlc(rows):
    for r in rows:
        vals = [r["open"], r["high"], r["low"], r["close"]]
        if any(v is None or v <= 0 for v in vals):
            yield r["date"], "ohlc_invalid", f"valores nulos o no positivos: {vals}"
        elif (
            r["high"] < max(r["open"], r["close"], r["low"]) - 1e-9
            or r["low"] > min(r["open"], r["close"], r["high"]) + 1e-9
        ):
            yield r["date"], "ohlc_inconsistent", f"O={r['open']} H={r['high']} L={r['low']} C={r['close']}"


def _positive(v):
    return v is not None and v > 0


def check_jumps(rows, max_abs_return: float):
    """Saltos diarios grandes.

    - big_jump: se mueven a la vez el cierre sin ajustar y el ajustado (movimiento real).
    - adjustment_artifact: salta solo el ajustado; el cierre sin ajustar no. Es un defecto del
      factor de ajuste de la fuente (no del mercado).
    - Un split (salta solo el cierre sin ajustar) no se marca.
    """
    prev_raw = prev_adj = None
    for r in rows:
        raw = r["close"]
        adj = r["adj_close"] if r["adj_close"] is not None else raw
        raw_ret = raw / prev_raw - 1 if _positive(raw) and prev_raw else 0.0
        adj_ret = adj / prev_adj - 1 if _positive(adj) and prev_adj else 0.0
        if abs(adj_ret) > max_abs_return:
            if abs(raw_ret) > max_abs_return:
                yield r["date"], "big_jump", f"retorno diario {raw_ret:+.1%}"
            else:
                yield (
                    r["date"],
                    "adjustment_artifact",
                    f"el cierre ajustado salta {adj_ret:+.1%} y el cierre sin ajustar {raw_ret:+.1%}",
                )
        if _positive(raw):
            prev_raw = raw
        if _positive(adj):
            prev_adj = adj


def check_zero_volume(rows):
    for r in rows:
        if r["volume"] is None or r["volume"] == 0:
            yield r["date"], "zero_volume", f"volumen={r['volume']}"


def check_gaps(rows, calendar=None, max_gap_business_days: int = 5):
    dates = [date.fromisoformat(r["date"]) for r in rows]
    if len(dates) < 2:
        return
    if calendar is not None:
        sessions = {d.date() for d in calendar.valid_days(dates[0], dates[-1])}
        for d in sorted(sessions - set(dates)):
            yield d.isoformat(), "missing_session", "sesión oficial sin datos"
        return
    # Sin calendario oficial: solo huecos largos, para no marcar festivos.
    for a, b in zip(dates, dates[1:]):
        missing = _weekdays_between(a, b)
        if missing > max_gap_business_days:
            yield b.isoformat(), "gap", f"{missing} días laborables sin datos desde {a}"


def check_source_mismatch(conn, instrument_id: int, tolerance: float):
    rows = conn.execute(
        """
        SELECT a.date AS date, a.source AS sa, b.source AS sb, a.close AS ca, b.close AS cb
        FROM prices_daily a JOIN prices_daily b
          ON a.instrument_id = b.instrument_id AND a.date = b.date AND a.source < b.source
        WHERE a.instrument_id = ? AND a.close > 0 AND b.close > 0
        """,
        (instrument_id,),
    ).fetchall()
    for r in rows:
        diff = r["ca"] / r["cb"] - 1
        if abs(diff) > tolerance:
            yield r["date"], "source_mismatch", f"{r['sa']}={r['ca']} vs {r['sb']}={r['cb']} ({diff:+.2%})"


def _store_issues(conn, issues: list[Issue]) -> None:
    """Guarda las incidencias. Las abiertas que ya no se detectan se retiran; las revisadas se conservan."""
    found = {(i.instrument_id, i.date, i.check, i.source) for i in issues}
    stale = [
        r["id"]
        for r in conn.execute(
            "SELECT id, instrument_id, date, check_name, source FROM quality_issues WHERE status = 'open'"
        )
        if (r["instrument_id"], r["date"], r["check_name"], r["source"]) not in found
    ]
    conn.executemany("DELETE FROM quality_issues WHERE id = ?", [(i,) for i in stale])
    now = storage.utc_now()
    conn.executemany(
        """INSERT OR IGNORE INTO quality_issues
           (instrument_id, date, check_name, source, detail, detected_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(i.instrument_id, i.date, i.check, i.source, i.detail, now) for i in issues],
    )
    conn.commit()


def run_checks(
    conn,
    max_abs_return: float = 0.25,
    tolerance: float = 0.005,
    max_gap_business_days: int = 5,
    use_calendar: bool = True,
) -> list[Issue]:
    calendar = _calendar() if use_calendar else None
    issues: list[Issue] = []
    for inst in conn.execute("SELECT id, ticker FROM instruments ORDER BY ticker").fetchall():
        sources = [
            r["source"]
            for r in conn.execute("SELECT DISTINCT source FROM prices_daily WHERE instrument_id = ?", (inst["id"],))
        ]
        for source in sources:
            rows = [
                dict(r)
                for r in conn.execute(
                    """SELECT date, open, high, low, close, adj_close, volume
                   FROM prices_daily WHERE instrument_id = ? AND source = ? ORDER BY date""",
                    (inst["id"], source),
                )
            ]
            found = []
            found += list(check_ohlc(rows))
            found += list(check_jumps(rows, max_abs_return))
            found += list(check_zero_volume(rows))
            found += list(check_gaps(rows, calendar, max_gap_business_days))
            for d, check, detail in found:
                issues.append(Issue(inst["id"], inst["ticker"], d, check, source, detail))
        for d, check, detail in check_source_mismatch(conn, inst["id"], tolerance):
            issues.append(Issue(inst["id"], inst["ticker"], d, check, "", detail))

    _store_issues(conn, issues)
    return issues


def run_fx_checks(conn, max_abs_return: float = 0.05, max_gap_business_days: int = 4) -> list[Issue]:
    """Controles sobre fx_daily: OHLC válido, saltos y huecos largos.

    Reutiliza `Issue` (campo `ticker` = nombre del par, `instrument_id` = id del par).
    El mercado de divisas no tiene festivos de bolsa, por eso solo se marcan huecos largos.
    """
    issues: list[Issue] = []
    for p in conn.execute("SELECT id, pair FROM fx_pairs ORDER BY pair").fetchall():
        sources = [
            r["source"] for r in conn.execute("SELECT DISTINCT source FROM fx_daily WHERE pair_id = ?", (p["id"],))
        ]
        for source in sources:
            rows = [
                dict(r)
                for r in conn.execute(
                    """SELECT date, open, high, low, close, close AS adj_close
                   FROM fx_daily WHERE pair_id = ? AND source = ? ORDER BY date""",
                    (p["id"], source),
                )
            ]
            found = list(check_ohlc(rows))
            found += list(check_jumps(rows, max_abs_return))
            found += list(check_gaps(rows, None, max_gap_business_days))
            for d, check, detail in found:
                issues.append(Issue(p["id"], p["pair"], d, check, source, detail))
    now = storage.utc_now()
    conn.executemany(
        """INSERT OR IGNORE INTO fx_quality_issues
           (pair_id, date, check_name, source, detail, detected_at) VALUES (?, ?, ?, ?, ?, ?)""",
        [(i.instrument_id, i.date, i.check, i.source, i.detail, now) for i in issues],
    )
    conn.commit()
    return issues


def compare_sources(conn, ticker: str, source_a: str = "ibkr", source_b: str = "yahoo") -> list[dict]:
    """Por año: sesiones comunes, diferencia mediana del cierre y cociente mediano de volúmenes (a/b)."""
    import statistics

    rows = conn.execute(
        """
        SELECT substr(a.date, 1, 4) AS year, a.close AS ca, b.close AS cb, a.volume AS va, b.volume AS vb
        FROM prices_daily a
        JOIN prices_daily b ON a.instrument_id = b.instrument_id AND a.date = b.date
        JOIN instruments i ON i.id = a.instrument_id
        WHERE i.ticker = ? AND a.source = ? AND b.source = ? AND a.close > 0 AND b.close > 0
        ORDER BY a.date
        """,
        (ticker, source_a, source_b),
    ).fetchall()
    by_year: dict[str, list] = {}
    for r in rows:
        by_year.setdefault(r["year"], []).append(r)
    out = []
    for year, rs in sorted(by_year.items()):
        diffs = [abs(r["ca"] / r["cb"] - 1) for r in rs]
        ratios = [r["va"] / r["vb"] for r in rs if r["va"] and r["vb"]]
        out.append(
            {
                "year": year,
                "common_sessions": len(rs),
                "median_close_diff": statistics.median(diffs),
                "median_volume_ratio": statistics.median(ratios) if ratios else None,
            }
        )
    return out
