"""Configuración del proyecto sp500-research."""

from __future__ import annotations

from pathlib import Path
from typing import Any

DATA_DIR = Path("data")
DB_PATH = DATA_DIR / "sp500_data.db"

INDEX_NAME = "SP500"
# Composición histórica (entradas y salidas del índice): repositorio público fja05680/sp500, licencia MIT.
CONSTITUENTS_URL = "https://raw.githubusercontent.com/fja05680/sp500/master/sp500_ticker_start_end.csv"
CONSTITUENTS_SOURCE = "fja05680/sp500"
MEMBERS_SINCE = "2016-01-01"  # solo se descargan los valores que estuvieron en el índice desde esta fecha

BENCHMARK = "SPY"  # ETF del S&P 500, referencia de comprar y mantener

IB_HOST = "127.0.0.1"
IB_PORT = 4002  # IB Gateway paper
IB_CLIENT_ID = 41  # distinto de ibex (17/21) y forex (31) para poder usarlos a la vez
IB_CURRENCY = "USD"
PACING_SECONDS = 11  # pausa entre peticiones históricas (límites de IB)
HISTORY_YEARS = 10
UPDATE_OVERLAP_DAYS = 7

# Estrategia M (momentum 6-1). Reglas fijadas el 2026-12-08, tras el laboratorio (research/laboratorio.py), sin
# cambiar nada: es la "Ranking · Momentum 6-1 (10 mejores)" del laboratorio. Una variante es una versión nueva.
STRATEGY_M: dict[str, Any] = {
    "name": "M (momentum 6-1)",
    "version": "1.0",
    "fixed": "2026-12-08",
    "params": {"lookback": 126, "skip": 21, "top_n": 10},
}
EXCLUDED_TICKERS = ("PARA",)  # IB devolvió precios de otro contrato (ver bitácora, 2026-12-07)
ORDERS_MIN_AMOUNT = 200.0  # momentum-orders avisa de órdenes menores (USD): la comisión mínima de 1 USD pesa más
