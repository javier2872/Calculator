"""Construye la serie consolidada `prices_best` a partir de las fuentes de `prices_daily`.

Reglas (todas explícitas, ninguna se aplica en silencio):
1. La fuente principal manda: si tiene una fila válida (cierre > 0) para esa fecha, se usa entera.
2. Si la principal no tiene la fecha, se rellena con la de respaldo, anotándolo en `note`.
   No se rellena con filas de respaldo sin volumen (0 o nulo): son días sin negociación,
   en los que Yahoo repite el cierre anterior.
3. Para los valores de `ADJ_CLOSE_OVERRIDES`, antes de su fecha límite el `adj_close` sale de la
   fuente de respaldo, anotándolo en `note`. Si el respaldo no tiene esa fecha, se toma el
   `adj_close` de la principal reescalado con el cociente respaldo/principal de la fecha más
   cercana (la anterior; si no hay, la siguiente). Así la serie no salta al mezclar escalas.
"""

from __future__ import annotations

from bisect import bisect_left
from typing import Any

from . import config, storage


def _valid(row) -> bool:
    return row is not None and row["close"] is not None and row["close"] > 0


def _rows_by_date(conn, instrument_id: int, source: str) -> dict:
    return {
        r["date"]: r
        for r in conn.execute(
            """SELECT date, open, high, low, close, adj_close, volume FROM prices_daily
           WHERE instrument_id = ? AND source = ?""",
            (instrument_id, source),
        )
    }


def build_best(
    conn,
    ticker: str | None = None,
    primary: str | None = None,
    fallback: str | None = None,
    adj_overrides: dict | None = None,
) -> dict:
    primary = primary or config.PRIMARY_SOURCE
    fallback = fallback or config.FALLBACK_SOURCE
    overrides = config.ADJ_CLOSE_OVERRIDES if adj_overrides is None else adj_overrides
    # Fragmentos SQL fijos; el ticker va siempre como parámetro.
    query = "SELECT id, ticker FROM instruments" + (" WHERE ticker = ?" if ticker else "") + " ORDER BY ticker"  # noqa: S608
    summary = {"instruments": 0, "rows": 0, "filled": 0, "skipped_no_trading": 0, "adj_overrides": 0, "adj_rescaled": 0}
    now = storage.utc_now()
    for inst in conn.execute(query, (ticker,) if ticker else ()).fetchall():
        main = _rows_by_date(conn, inst["id"], primary)
        back = _rows_by_date(conn, inst["id"], fallback)
        cutoff = (overrides.get(inst["ticker"]) or {}).get("before")
        ratio_dates, ratios = [], []
        if cutoff:
            for d_ in sorted(main):
                m_, b_ = main[d_], back.get(d_)
                if d_ < cutoff and _valid(m_) and m_["adj_close"] and b_ is not None and b_["adj_close"]:
                    ratio_dates.append(d_)
                    ratios.append(b_["adj_close"] / m_["adj_close"])
        out = []
        base: Any
        b: Any
        for date_ in sorted(set(main) | set(back)):
            m, b = main.get(date_), back.get(date_)
            notes = []
            if _valid(m):
                base, price_source = m, primary
            elif _valid(b):
                if not b["volume"]:
                    summary["skipped_no_trading"] += 1
                    continue
                base, price_source = b, fallback
                notes.append(f"fila rellenada desde {fallback}")
                summary["filled"] += 1
            else:
                continue
            adj, adj_source = base["adj_close"], price_source
            if cutoff and date_ < cutoff:
                if b is not None and b["adj_close"] is not None:
                    adj, adj_source = b["adj_close"], fallback
                    if price_source != fallback:
                        notes.append(f"adj_close de {fallback} (defecto de ajuste de {primary})")
                        summary["adj_overrides"] += 1
                elif adj is not None and ratios:
                    i = bisect_left(ratio_dates, date_)
                    ratio = ratios[i - 1] if i > 0 else ratios[0]
                    adj, adj_source = adj * ratio, f"{primary}*{fallback}"
                    notes.append(f"adj_close de {primary} reescalado a la escala de {fallback}")
                    summary["adj_rescaled"] += 1
            out.append(
                (
                    inst["id"],
                    date_,
                    base["open"],
                    base["high"],
                    base["low"],
                    base["close"],
                    adj,
                    base["volume"],
                    price_source,
                    adj_source,
                    "; ".join(notes) or None,
                    now,
                )
            )
        conn.execute("DELETE FROM prices_best WHERE instrument_id = ?", (inst["id"],))
        conn.executemany(
            """INSERT INTO prices_best (instrument_id, date, open, high, low, close, adj_close, volume,
                                        price_source, adj_source, note, built_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            out,
        )
        conn.commit()
        summary["instruments"] += 1
        summary["rows"] += len(out)
    return summary
