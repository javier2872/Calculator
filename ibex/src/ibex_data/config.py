"""Configuración del recolector de datos del Ibex 35."""

from pathlib import Path
from typing import Any

DATA_DIR = Path("data")
DB_PATH = DATA_DIR / "market_data.db"
UNIVERSE_CSV = DATA_DIR / "reference" / "ibex_universe.csv"

# Histórico por defecto (años).
HISTORY_YEARS = 10

# Conexión a Interactive Brokers (IB Gateway o TWS en modo PAPER al principio).
# Puertos habituales: IB Gateway paper 4002 / live 4001; TWS paper 7497 / live 7496.
IB_HOST = "127.0.0.1"
IB_PORT = 4002
IB_CLIENT_ID = 17

# Código de IB para la Bolsa de Madrid. VERIFÍCALO en tu cuenta antes del primer uso.
IB_PRIMARY_EXCHANGE = "BM"

# Pausa entre peticiones históricas para respetar los límites de IB (segundos).
PACING_SECONDS = 11
# Años por petición (IB limita la duración de cada petición).
CHUNK_YEARS = 1

# En la actualización incremental se vuelven a pedir los últimos N días,
# porque los precios ajustados cambian cuando hay dividendos o splits.
UPDATE_OVERLAP_DAYS = 30

# Controles de calidad.
MAX_ABS_RETURN = 0.25  # salto diario máximo antes de marcarlo como sospechoso
SOURCE_TOLERANCE = 0.005  # diferencia máxima de cierre entre dos fuentes (0,5 %)
MAX_GAP_BUSINESS_DAYS = 5  # huecos tolerados si no hay calendario oficial

# --- Divisas (cruces del euro) ---
FX_PAIRS_CSV = DATA_DIR / "reference" / "fx_pairs.csv"
FX_MAX_ABS_RETURN = 0.05  # salto diario máximo en divisas antes de marcarlo como sospechoso
FX_MAX_GAP_BUSINESS_DAYS = 4
MACRO_SERIES_CSV = DATA_DIR / "reference" / "macro_series.csv"
METALCHARTS_FIRST_YEAR = 2016  # primer año que se descarga del oro (MetalCharts)
METALCHARTS_PAUSE_SECONDS = 1.0  # pausa entre años, para no saturar el servicio
QUALITY_REVIEWS_CSV = DATA_DIR / "reference" / "quality_reviews.csv"

# --- Yahoo Finance (segunda fuente, solo para contrastar) ---
YAHOO_SUFFIX = ".MC"  # Bolsa de Madrid: SAN -> SAN.MC
YAHOO_SYMBOL_OVERRIDES: dict[str, str] = {}  # p. ej. {"MTS": "MTS.MC"} si un símbolo difiere
YAHOO_PAUSE_SECONDS = 1.5  # pausa entre valores, para no saturar el servicio


def yahoo_symbol(ticker: str) -> str:
    return YAHOO_SYMBOL_OVERRIDES.get(ticker, f"{ticker}{YAHOO_SUFFIX}")


# --- Serie consolidada (prices_best) ---
PRIMARY_SOURCE = "ibkr"
FALLBACK_SOURCE = "yahoo"
# Valores cuyo adj_close de la fuente principal es defectuoso hasta una fecha (exclusiva):
# antes de esa fecha se usa el adj_close de la fuente de respaldo.
ADJ_CLOSE_OVERRIDES = {
    "IAG": {"before": "2020-07-02"},  # el factor de ajuste de IB salta ese día sin motivo (ver quality_reviews.csv)
}

# --- Estrategia A: "tendencia confirmada" (MACD + RSI). Parámetros FIJOS: no se ajustan viendo resultados ---
STRATEGY_A: dict[str, Any] = {
    "name": "macd_rsi_tendencia",
    "version": "1.0",
    "params": {
        "macd_fast": 12,
        "macd_slow": 26,
        "macd_signal": 9,
        "rsi_period": 14,
        "rsi_max_buy": 70,
        "rsi_high": 70,
        "rsi_low": 30,
    },
}
# --- Estrategia B: momentum 12-1 + filtro del Ibex + control de volatilidad. Parámetros FIJOS ---
# Elegida el 2026-12-03 tras comparar 40 estrategias (ver CLAUDE.md). No se ajustan viendo resultados:
# una variante nueva es una versión nueva.
STRATEGY_B: dict[str, Any] = {
    "name": "momentum_filtro_vol",
    "version": "1.0",
    "params": {
        "lookback": 252,  # sesiones (12 meses)
        "skip": 21,  # se ignora el último mes
        "top_n": 10,  # valores en cartera, a partes iguales
        "market_sma": 200,  # filtro: Ibex a partes iguales sobre su media de 200 sesiones
        "vol_target": 0.15,  # volatilidad anual objetivo
        "vol_window": 60,  # sesiones para medir la volatilidad
        "max_exposure": 1.0,
    },  # nunca más del 100 % invertido (sin apalancamiento)
}
COST_PER_SIDE = 0.001  # 0,1 % por operación (entrada y salida)
ORDERS_MIN_AMOUNT = 300.0  # strategy-b-orders avisa de órdenes menores (la comisión mínima de IB pesa más)
OUTCOME_HORIZONS = (5, 20, 60)  # sesiones tras la señal
CONTEXT_FX_PAIR = "EURUSD"
CONTEXT_FX_LOOKBACK = 20  # sesiones
CONTEXT_ECB_CODE = "ECB_DFR"
CONTEXT_FED_CODE = "FED_FUNDS"
BENCHMARK_SYMBOL = "^IBEX"
