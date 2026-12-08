"""Órdenes para llevar la cartera (paper o real) a la cartera objetivo de la estrategia M.

- Pesos objetivo: los de la última decisión de fin de mes (ver momentum.current).
- Acciones objetivo = capital (USD) × peso / precio, redondeado hacia abajo: a acciones enteras, o con fracciones
  (4 decimales, como las registra IB; en TWS se puede poner el importe en USD en lugar de acciones).
- Precio: último cierre ajustado de la base (el último coincide con el cierre real del mercado).
- Lo que ya tienes se lee de un CSV `ticker,shares`; un valor que tienes y no está en el objetivo se vende entero.
- Solo calcula: no se conecta a IB ni envía nada. Las órdenes las introduce Javier en TWS.
"""

from __future__ import annotations

import csv
import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path

FRACTION_DECIMALS = 4


@dataclass
class OrderLine:
    ticker: str
    price: float | None
    weight: float  # peso objetivo sobre el capital
    target: float  # acciones objetivo
    current: float  # acciones que ya tienes
    delta: float  # + comprar, − vender

    @property
    def amount(self) -> float:
        return abs(self.delta) * (self.price or 0.0)


def read_holdings(path: str | Path) -> dict[str, float]:
    """CSV con columnas `ticker,shares` (una fila por valor; admite fracciones). Filas con 0 acciones se ignoran."""
    out: dict[str, float] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or {"ticker", "shares"} - {f.strip().lower() for f in reader.fieldnames}:
            raise ValueError(f"{path}: hacen falta las columnas ticker,shares")
        for row in reader:
            r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if not r["ticker"]:
                continue
            shares = float(r["shares"] or 0)
            if shares < 0:
                raise ValueError(f"{path}: {r['ticker']} tiene acciones negativas (la estrategia no opera en corto)")
            if shares:
                t = r["ticker"].upper()
                out[t] = out.get(t, 0.0) + shares
    return out


def _round_down(x: float, fractions: bool) -> float:
    # el 1e-9 evita que 24,9999999 (error de coma flotante) se quede en 24 en vez de 25
    if not fractions:
        return float(math.floor(x + 1e-9))
    f = 10**FRACTION_DECIMALS
    return math.floor(x * f + 1e-6) / f


def plan_orders(
    weights: dict[str, float],
    prices: dict[str, float],
    capital: float,
    holdings: dict[str, float] | None = None,
    fractions: bool = False,
) -> list[OrderLine]:
    if capital <= 0:
        raise ValueError("el capital tiene que ser mayor que 0")
    holdings = holdings or {}
    lines = []
    for t in sorted(set(weights) | set(holdings)):
        w, price, cur = weights.get(t, 0.0), prices.get(t), holdings.get(t, 0.0)
        if w > 0 and not price:
            raise ValueError(f"no hay precio de {t}: actualiza los datos (prices-update)")
        target = _round_down(capital * w / price, fractions) if w > 0 and price else 0.0
        lines.append(OrderLine(t, price, w, target, cur, round(target - cur, FRACTION_DECIMALS)))
    lines.sort(key=lambda x: (-x.weight, x.ticker))
    return lines


def last_prices(conn: sqlite3.Connection) -> tuple[dict[str, float], dict[str, str]]:
    """Último cierre ajustado de cada valor y su fecha."""
    rows = conn.execute(
        """SELECT i.ticker, p.date, p.adj_close FROM prices_daily p JOIN instruments i ON i.id = p.instrument_id
           WHERE p.adj_close > 0 AND p.date = (SELECT MAX(date) FROM prices_daily q
                                               WHERE q.instrument_id = p.instrument_id AND q.adj_close > 0)"""
    ).fetchall()
    return {r[0]: r[2] for r in rows}, {r[0]: r[1] for r in rows}
