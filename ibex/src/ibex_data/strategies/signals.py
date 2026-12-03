"""Genera y guarda las señales de la estrategia A, con los indicadores y el contexto del euro y los tipos."""

from __future__ import annotations

import json
from bisect import bisect_right

from trading_core import indicators

from .. import config, storage
from . import macd_rsi as strategy


def params_key(p: dict) -> str:
    return f"macd{p['macd_fast']}-{p['macd_slow']}-{p['macd_signal']}_rsi{p['rsi_period']}"


def load_series(conn, instrument_id: int):
    """Fechas y cierres ajustados de prices_best, ordenados."""
    rows = conn.execute(
        "SELECT date, adj_close FROM prices_best WHERE instrument_id = ? AND adj_close > 0 ORDER BY date",
        (instrument_id,),
    ).fetchall()
    return [r["date"] for r in rows], [r["adj_close"] for r in rows]


class Context:
    """EUR/USD a N sesiones y diferencial BCE - Fed, 'tal como se conocía' en cada fecha."""

    def __init__(self, conn):
        fx = conn.execute(
            """SELECT d.date, d.close FROM fx_daily d JOIN fx_pairs p ON p.id = d.pair_id
               WHERE p.pair = ? AND d.close > 0 ORDER BY d.date""",
            (config.CONTEXT_FX_PAIR,),
        ).fetchall()
        self.fx_dates = [r["date"] for r in fx]
        self.fx_close = [r["close"] for r in fx]
        self.ecb = self._macro(conn, config.CONTEXT_ECB_CODE)
        self.fed = self._macro(conn, config.CONTEXT_FED_CODE)

    @staticmethod
    def _macro(conn, code):
        rows = conn.execute(
            """SELECT o.date, o.value FROM macro_observations o JOIN macro_series s ON s.id = o.series_id
               WHERE s.code = ? ORDER BY o.date""",
            (code,),
        ).fetchall()
        return [r["date"] for r in rows], [r["value"] for r in rows]

    @staticmethod
    def _last(series, date):
        dates, values = series
        i = bisect_right(dates, date) - 1
        return values[i] if i >= 0 else None

    def at(self, date: str) -> dict:
        i = bisect_right(self.fx_dates, date) - 1
        fx_ret = None
        if i - config.CONTEXT_FX_LOOKBACK >= 0:
            fx_ret = self.fx_close[i] / self.fx_close[i - config.CONTEXT_FX_LOOKBACK] - 1
        ecb, fed = self._last(self.ecb, date), self._last(self.fed, date)
        spread = ecb - fed if ecb is not None and fed is not None else None
        return {"eurusd_ret_20d": fx_ret, "ecb_minus_fed": spread}


def run_strategy(conn, ticker: str | None = None, start: str | None = None, strategy_cfg: dict | None = None) -> dict:
    cfg = strategy_cfg or config.STRATEGY_A
    p = cfg["params"]
    key = params_key(p)
    ctx = Context(conn)
    # Fragmentos SQL fijos; el ticker va siempre como parámetro.
    query = "SELECT id, ticker FROM instruments" + (" WHERE ticker = ?" if ticker else "") + " ORDER BY ticker"  # noqa: S608
    summary = {"instruments": 0, "signals": 0, "buy": 0, "sell": 0}
    now = storage.utc_now()
    for inst in conn.execute(query, (ticker,) if ticker else ()).fetchall():
        dates, closes = load_series(conn, inst["id"])
        if not dates:
            continue
        line, sig, hist = indicators.macd(closes, p["macd_fast"], p["macd_slow"], p["macd_signal"])
        rs = indicators.rsi(closes, p["rsi_period"])
        conn.execute("DELETE FROM indicators_daily WHERE instrument_id = ? AND params_key = ?", (inst["id"], key))
        conn.executemany(
            "INSERT INTO indicators_daily (instrument_id, date, params_key, macd, macd_signal, macd_hist, rsi) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(inst["id"], d, key, line[i], sig[i], hist[i], rs[i]) for i, d in enumerate(dates)],
        )
        found = [s for s in strategy.generate(dates, hist, rs, p) if not start or s["date"] >= start]
        conn.execute(
            "DELETE FROM signals WHERE strategy = ? AND version = ? AND instrument_id = ?"  # noqa: S608
            + (" AND date >= ?" if start else ""),
            (cfg["name"], cfg["version"], inst["id"]) + ((start,) if start else ()),
        )
        rows = []
        for s in found:
            i = s["index"]
            feats = {
                "macd": line[i],
                "macd_signal": sig[i],
                "macd_hist": hist[i],
                "rsi": rs[i],
                "rsi_flag": strategy.rsi_flag(rs[i], p["rsi_high"], p["rsi_low"]),
                **ctx.at(s["date"]),
            }
            rows.append(
                (cfg["name"], cfg["version"], inst["id"], s["date"], s["signal"], closes[i], json.dumps(feats), now)
            )
            summary[s["signal"]] += 1
        conn.executemany(
            "INSERT INTO signals (strategy, version, instrument_id, date, signal, price_adj, features, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
        summary["instruments"] += 1
        summary["signals"] += len(rows)
    return summary
