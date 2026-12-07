"""Datos de divisas del G10 y laboratorio de estrategias.

Uso:
    forex-data init-db
    forex-data load-reference                                # monedas (con series de FRED) y pares
    forex-data fx-backfill [--years 10] [--pair EURUSD]      # precios diarios desde IB (Gateway abierto)
    forex-data fx-update   [--pair EURUSD]                   # incremental
    forex-data fx-backfill-hourly [--years 5] [--pair EURUSD]  # velas de 1 hora con spread (lento: límites de IB)
    forex-data fx-update-hourly   [--pair EURUSD]             # velas de 1 hora, incremental
    forex-data import-fx-csv --pair EURUSD --file eurusd.csv  # columnas: date,open,high,low,close
    forex-data macro-update [--code RATE_USD]                # tipos de interés e inflación desde FRED
    forex-data import-macro-csv --code RATE_JPY --file jp.csv  # columnas: date,value
    forex-data status
    forex-data lab [--from 2018-01-01] [--split 2022-01-01]  # todas las estrategias, misma metodología que el Ibex
    forex-data lab-hourly [--capital 5000]                 # 4 estrategias por horas con costes reales de IB
    forex-data positions --strategy "Carry + momentum"       # pesos que toca tener hoy
"""

from __future__ import annotations

import argparse

from .. import config, storage
from . import data, research

COMMAND_GROUPS = (data, research)


def build_parser() -> tuple[argparse.ArgumentParser, dict]:
    parser = argparse.ArgumentParser(
        prog="forex-data", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    handlers: dict = {}
    for group in COMMAND_GROUPS:
        handlers.update(group.register(sub))
    return parser, handlers


def main(argv=None) -> int:
    parser, handlers = build_parser()
    args = parser.parse_args(argv)
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = storage.connect(config.DB_PATH)
    storage.init_db(conn)
    return handlers[args.cmd](conn, args) or 0
