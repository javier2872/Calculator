"""Configuración del proyecto forex-research."""

from pathlib import Path

DATA_DIR = Path("data")
DB_PATH = DATA_DIR / "fx_data.db"
CURRENCIES_CSV = DATA_DIR / "reference" / "currencies.csv"
PAIRS_CSV = DATA_DIR / "reference" / "fx_pairs.csv"

# --- Interactive Brokers (IB Gateway paper: 4002; TWS paper: 7497) ---
IB_HOST = "127.0.0.1"
IB_PORT = 4002
IB_CLIENT_ID = 31  # distinto del proyecto ibex (21) para poder usar ambos a la vez
PACING_SECONDS = 11  # pausa entre peticiones históricas (límites de IB)
CHUNK_YEARS = 1
HISTORY_YEARS = 10
UPDATE_OVERLAP_DAYS = 7
HOURLY_YEARS = 5  # velas de 1 hora: años que descarga fx-backfill-hourly
HOURLY_CHUNK_DAYS = 30  # días por petición a IB (dos peticiones por tramo: MIDPOINT y BID_ASK)

# --- Moneda de referencia para calcular el valor de cada moneda y los cruces ---
ANCHOR = "USD"

# --- Datos mensuales/trimestrales de FRED (tipos e inflación): la observación del periodo P se publica
#     después de que acabe. Se usa solo desde el primer día del periodo P + LAG (sin mirar al futuro).
MONTHLY_LAG_MONTHS = 2
QUARTERLY_LAG_MONTHS = 4
# Un dato que no se renueva deja de usarse: meses sin observación nueva (contados desde que se publicó la última).
# Evita usar como actual una serie que su fuente ha dejado de actualizar (p. ej. la inflación de la OCDE en FRED,
# congelada en 2025 para GBP, JPY, CAD, AUD y NZD).
MAX_STALE_MONTHS_CPI = 6
MAX_STALE_MONTHS_RATE = 12

# --- Laboratorio ---
EVAL_START = "2018-01-01"  # primer día evaluado (antes hace falta historia para los indicadores)
SPLIT_DATE = "2022-01-01"  # elección antes de esta fecha, validación después
DEFAULT_COST_BP = 2.0  # coste por lado si un par no tiene cost_bp en fx_pairs.csv
VOL_TARGET = 0.10  # volatilidad anual objetivo de las versiones con control de volatilidad
VOL_WINDOW = 60
MAX_LEVERAGE = 3.0  # apalancamiento máximo del control de volatilidad (habitual en divisas)
