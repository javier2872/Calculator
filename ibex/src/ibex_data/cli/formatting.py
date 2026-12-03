"""Formato común de los informes de la línea de comandos."""

from __future__ import annotations


def _pct(v, width=8):
    return f"{v:>{width}.1%}" if v is not None else f"{'-':>{width}}"
