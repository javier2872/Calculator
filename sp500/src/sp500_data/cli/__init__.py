"""Línea de comandos `sp500-data`."""

from .data import collect
from .main import build_parser, main

__all__ = ["build_parser", "collect", "main"]
