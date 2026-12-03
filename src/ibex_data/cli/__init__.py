"""Línea de comandos `ibex-data`, organizada por temas (datos, calidad, macro, estrategias)."""

from .collect import collect, collect_fx, collect_macro
from .main import build_parser, main

__all__ = ["build_parser", "collect", "collect_fx", "collect_macro", "main"]
