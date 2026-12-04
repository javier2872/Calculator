"""Órdenes para llevar la cartera real (o paper) a la cartera objetivo de la estrategia B.

- Pesos objetivo: los de la última decisión de fin de mes, multiplicados por el control de volatilidad de hoy
  (lo mismo que muestra `strategy-b-now`). Si el filtro del Ibex está en liquidez, el objetivo es no tener nada.
- Acciones objetivo = parte entera de (capital × peso / precio): en BME no se compran fracciones.
- Precio: último cierre SIN ajustar de cada valor (el que se ve en el mercado), no el ajustado del backtest.
- Lo que ya tienes se lee de un CSV `ticker,shares`; un valor que tienes y no está en el objetivo se vende entero.
- Solo calcula: no se conecta a IB ni envía nada. Las órdenes las introduce Javier en TWS.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass
class OrderLine:
    ticker: str
    price: float | None
    weight: float  # peso objetivo sobre el capital
    target: int  # acciones objetivo
    current: int  # acciones que ya tienes
    delta: int  # + comprar, − vender

    @property
    def amount(self) -> float:
        return abs(self.delta) * (self.price or 0.0)


def current_targets(res) -> dict[str, float]:
    """Pesos objetivo de hoy por ticker (vacío si el filtro manda estar en liquidez o no hay decisión aún)."""
    if not res.targets:
        return {}
    last = max(res.targets)
    if not res.filter_on[res.dates.index(last)]:
        return {}
    scale = res.scale[-1]
    return {res.market.tickers[k]: w * scale for k, w, _, _ in res.targets[last]}


def read_holdings(path: str | Path) -> dict[str, int]:
    """CSV con columnas `ticker,shares` (una fila por valor). Filas con 0 acciones se ignoran."""
    out: dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or {"ticker", "shares"} - {f.strip().lower() for f in reader.fieldnames}:
            raise ValueError(f"{path}: hacen falta las columnas ticker,shares")
        for row in reader:
            r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if not r["ticker"]:
                continue
            shares = int(float(r["shares"] or 0))
            if shares < 0:
                raise ValueError(f"{path}: {r['ticker']} tiene acciones negativas (la estrategia no opera en corto)")
            if shares:
                out[r["ticker"].upper()] = out.get(r["ticker"].upper(), 0) + shares
    return out


def plan_orders(
    weights: dict[str, float], prices: dict[str, float], capital: float, holdings: dict[str, int] | None = None
) -> list[OrderLine]:
    if capital <= 0:
        raise ValueError("el capital tiene que ser mayor que 0")
    holdings = holdings or {}
    lines = []
    for t in sorted(set(weights) | set(holdings)):
        w, price, cur = weights.get(t, 0.0), prices.get(t), holdings.get(t, 0)
        if w > 0 and not price:
            raise ValueError(f"no hay precio de {t}: actualiza los datos (update y build-best)")
        # el 1e-9 evita que 24,9999999 (error de coma flotante) se quede en 24 en vez de 25
        target = math.floor(capital * w / price + 1e-9) if w > 0 and price else 0
        lines.append(OrderLine(t, price, w, target, cur, target - cur))
    lines.sort(key=lambda x: (-x.weight, x.ticker))
    return lines


def last_prices(conn) -> tuple[dict[str, float], dict[str, str]]:
    """Último cierre sin ajustar de cada valor en prices_best, y su fecha."""
    rows = conn.execute(
        """SELECT i.ticker, p.date, p.close FROM prices_best p JOIN instruments i ON i.id = p.instrument_id
           WHERE p.close > 0 AND p.date = (SELECT MAX(date) FROM prices_best q
                                            WHERE q.instrument_id = p.instrument_id AND q.close > 0)"""
    ).fetchall()
    return {r[0]: r[2] for r in rows}, {r[0]: r[1] for r in rows}
