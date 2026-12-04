"""Recolector de datos diarios del Ibex 35.

Uso:
    ibex-data init-db
    ibex-data load-universe [--csv ibex_universe.csv] [--as-of 2026-11-29]
    ibex-data backfill [--years 10] [--ticker SAN]      # descarga completa
    ibex-data update   [--ticker SAN]                   # incremental
    ibex-data import-csv --ticker SAN --file san.csv --source otra_fuente
    ibex-data quality
    ibex-data load-fx [--csv fx_pairs.csv]               # EURUSD, EURGBP, EURJPY, EURCNH
    ibex-data fx-backfill [--years 10] [--pair EURUSD]
    ibex-data fx-update   [--pair EURUSD]
    ibex-data fx-quality
    ibex-data load-macro [--csv macro_series.csv]
    ibex-data macro-update [--code ECB_DFR]              # series con provider=fred o metalcharts
    ibex-data import-macro-csv --code BOE_BANK_RATE --file boe.csv   # date,value
    ibex-data import-meetings --file reuniones.csv       # bank,meeting_date
    ibex-data next-meetings
    ibex-data status                                               # resumen de lo que hay en la base
    ibex-data quality [--all]                                      # solo las incidencias abiertas (--all: todas)
    ibex-data review-issue --ticker GRF --date 2024-01-09 --status real_event [--check big_jump] [--note "..."]
    ibex-data import-reviews [--file data/reference/quality_reviews.csv]
    ibex-data yahoo-backfill [--years 10] [--ticker SAN]           # segunda fuente (Yahoo Finance)
    ibex-data yahoo-update   [--ticker SAN]
    ibex-data compare-sources --ticker SAN                         # IB frente a Yahoo, por año
    ibex-data build-best [--ticker IAG]                            # serie consolidada (IB + huecos de Yahoo)
    ibex-data run-strategy [--ticker SAN] [--from 2018-01-01]      # indicadores y señales de la estrategia A
    ibex-data evaluate-signals                                     # resultados a 5/20/60 sesiones y operaciones
    ibex-data signals-report                                       # informe (provisional, ver README)
    ibex-data benchmark-backfill [--years 10]                      # ^IBEX desde Yahoo, como referencia
    ibex-data run-strategy-b                                       # estrategia B (momentum + filtro + volatilidad)
    ibex-data strategy-b-report [--from 2018-01-01]                # informe B frente a comprar y mantener
    ibex-data strategy-b-now                                       # qué cartera toca tener ahora (para paper trading)
    ibex-data strategy-b-orders --capital 5000 [--holdings cartera.csv]  # acciones a comprar/vender (ticker,shares)
    ibex-data find-symbol sabadell                                 # busca el símbolo en IB (Gateway abierto)
"""

from __future__ import annotations

import argparse

from .. import config, storage
from . import data, macro, quality, strategies

COMMAND_GROUPS = (data, quality, macro, strategies)


def build_parser() -> tuple[argparse.ArgumentParser, dict]:
    parser = argparse.ArgumentParser(
        prog="ibex-data", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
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


if __name__ == "__main__":
    raise SystemExit(main())
