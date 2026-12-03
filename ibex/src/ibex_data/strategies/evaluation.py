"""Evaluación de las señales: resultados a 5/20/60 sesiones, operaciones simuladas y comparación con comprar y mantener.

Convenciones (todas explícitas):
- Entrada y salida: apertura de la SESIÓN SIGUIENTE a la señal (nunca el cierre de la propia señal).
- Todos los precios en escala ajustada: apertura ajustada = open * adj_close / close del mismo día.
- Solo posiciones largas, una por valor. Una compra con posición abierta o una venta sin posición se ignoran.
- Costes: `cost` por cada lado (entrada y salida).
"""

from __future__ import annotations

import statistics
from typing import Any

from .. import config


def _load_prices(conn, instrument_id: int):
    rows = conn.execute(
        """SELECT date, open, close, adj_close FROM prices_best
           WHERE instrument_id = ? AND close > 0 AND adj_close > 0 AND open > 0 ORDER BY date""",
        (instrument_id,),
    ).fetchall()
    dates = [r["date"] for r in rows]
    adj_open = [r["open"] * r["adj_close"] / r["close"] for r in rows]
    adj_close = [r["adj_close"] for r in rows]
    return dates, adj_open, adj_close


def evaluate(conn, strategy_name: str, version: str, horizons=None, cost: float | None = None) -> dict:
    horizons = tuple(horizons or config.OUTCOME_HORIZONS)
    cost = config.COST_PER_SIDE if cost is None else cost
    summary = {"signals": 0, "trades": 0, "open_trades": 0}
    conn.execute("DELETE FROM trades WHERE strategy = ? AND version = ?", (strategy_name, version))
    for inst in conn.execute(
        "SELECT DISTINCT instrument_id FROM signals WHERE strategy = ? AND version = ?", (strategy_name, version)
    ).fetchall():
        iid = inst["instrument_id"]
        dates, adj_open, adj_close = _load_prices(conn, iid)
        index = {d: i for i, d in enumerate(dates)}
        sigs = conn.execute(
            "SELECT id, date, signal FROM signals WHERE strategy = ? AND version = ? "
            "AND instrument_id = ? ORDER BY date",
            (strategy_name, version, iid),
        ).fetchall()
        position = None  # (entry_idx)
        for s in sigs:
            i = index.get(s["date"])
            if i is None:
                continue
            summary["signals"] += 1
            entry_idx = i + 1
            entry_price = adj_open[entry_idx] if entry_idx < len(dates) else None
            rets = {}
            for h in horizons:
                j = i + h
                rets[h] = adj_close[j] / entry_price - 1 if entry_price and j < len(dates) else None
            conn.execute(
                "INSERT OR REPLACE INTO signal_outcomes (signal_id, entry_date, entry_price, ret_5, ret_20, ret_60) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    s["id"],
                    dates[entry_idx] if entry_price else None,
                    entry_price,
                    rets.get(5),
                    rets.get(20),
                    rets.get(60),
                ),
            )
            if entry_price is None:
                continue
            if s["signal"] == "buy" and position is None:
                position = entry_idx
            elif s["signal"] == "sell" and position is not None:
                _save_trade(conn, strategy_name, version, iid, dates, adj_open, position, entry_idx, cost, "closed")
                summary["trades"] += 1
                position = None
        if position is not None:  # sigue abierta: se valora al último cierre
            last = len(dates) - 1
            _save_trade(
                conn,
                strategy_name,
                version,
                iid,
                dates,
                adj_open,
                position,
                last,
                cost,
                "open",
                exit_price=adj_close[last],
            )
            summary["trades"] += 1
            summary["open_trades"] += 1
        conn.commit()
    return summary


def _save_trade(conn, name, version, iid, dates, adj_open, entry_idx, exit_idx, cost, status, exit_price=None):
    entry_price = adj_open[entry_idx]
    exit_price = adj_open[exit_idx] if exit_price is None else exit_price
    gross = exit_price / entry_price - 1
    net = exit_price * (1 - cost) / (entry_price * (1 + cost)) - 1
    conn.execute(
        """INSERT INTO trades (strategy, version, instrument_id, entry_date, entry_price, exit_date, exit_price,
                               gross_ret, net_ret, holding_days, status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            version,
            iid,
            dates[entry_idx],
            entry_price,
            dates[exit_idx],
            exit_price,
            gross,
            net,
            exit_idx - entry_idx,
            status,
        ),
    )


def _compound(values):
    total = 1.0
    for v in values:
        total *= 1 + v
    return total - 1


def report(conn, strategy_name: str, version: str) -> dict:
    """Estadísticas agregadas. Devuelve un diccionario; la presentación está en el CLI."""
    trades = conn.execute(
        """SELECT t.*, i.ticker FROM trades t JOIN instruments i ON i.id = t.instrument_id
           WHERE t.strategy = ? AND t.version = ? ORDER BY i.ticker, t.entry_date""",
        (strategy_name, version),
    ).fetchall()
    out: dict[str, Any] = {"n_trades": len(trades), "per_instrument": [], "outcomes": {}}
    if not trades:
        return out
    net = [t["net_ret"] for t in trades]
    out.update(
        {
            "win_rate": sum(1 for v in net if v > 0) / len(net),
            "mean_net": statistics.mean(net),
            "median_net": statistics.median(net),
            "mean_holding_days": statistics.mean(t["holding_days"] for t in trades),
            "open_trades": sum(1 for t in trades if t["status"] == "open"),
            "first_entry": min(t["entry_date"] for t in trades),
            "last_exit": max(t["exit_date"] for t in trades),
        }
    )
    by_inst: dict[str, list] = {}
    for t in trades:
        by_inst.setdefault(t["ticker"], []).append(t)
    for ticker, ts in by_inst.items():
        iid = ts[0]["instrument_id"]
        dates, adj_open, adj_close = _load_prices(conn, iid)
        first = min(t["entry_date"] for t in ts)
        # comprar y mantener: desde la primera entrada de la estrategia hasta la última fecha disponible
        i0 = dates.index(first) if first in dates else None
        bh = adj_close[-1] / adj_open[i0] - 1 if i0 is not None else None
        days = sum(t["holding_days"] for t in ts)
        span = len(dates) - (i0 or 0)
        out["per_instrument"].append(
            {
                "ticker": ticker,
                "trades": len(ts),
                "strategy_return": _compound([t["net_ret"] for t in ts]),
                "buy_hold_return": bh,
                "time_in_market": days / span if span else None,
            }
        )
    for sig in ("buy", "sell"):
        rows = conn.execute(
            """SELECT o.ret_5, o.ret_20, o.ret_60 FROM signal_outcomes o JOIN signals s ON s.id = o.signal_id
               WHERE s.strategy = ? AND s.version = ? AND s.signal = ?""",
            (strategy_name, version, sig),
        ).fetchall()
        out["outcomes"][sig] = {"n": len(rows)}
        for h in ("ret_5", "ret_20", "ret_60"):
            vals = [r[h] for r in rows if r[h] is not None]
            out["outcomes"][sig][h] = statistics.mean(vals) if vals else None
    bench = conn.execute(
        "SELECT date, adj_close FROM benchmark_daily WHERE symbol = ? AND adj_close > 0 ORDER BY date",
        (config.BENCHMARK_SYMBOL,),
    ).fetchall()
    if bench:
        sel = [b for b in bench if b["date"] >= out["first_entry"]]
        if len(sel) > 1:
            out["benchmark_return"] = sel[-1]["adj_close"] / sel[0]["adj_close"] - 1
    return out
