"""Fuentes de datos compartidas: Interactive Brokers, FRED, MetalCharts, CSV y utilidades HTTP."""

from .common import _to_date, to_date
from .csv_files import load_csv_rows, load_macro_csv
from .fred import fetch_fred, parse_fred_csv
from .http import get_json, get_text
from .ibkr import IBKRFxSource, IBKRSource, adjusted_duration
from .metalcharts import fetch_metalcharts, parse_metalcharts_csv

__all__ = [
    "IBKRFxSource",
    "IBKRSource",
    "_to_date",
    "adjusted_duration",
    "fetch_fred",
    "fetch_metalcharts",
    "get_json",
    "get_text",
    "load_csv_rows",
    "load_macro_csv",
    "parse_fred_csv",
    "parse_metalcharts_csv",
    "to_date",
]
