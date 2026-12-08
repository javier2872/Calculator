"""Datos del S&P 500 para investigación (composición histórica y precios ajustados de IB).

Uso (desde la carpeta sp500, con IB Gateway paper abierto para las descargas):
    sp500-data init-db
    sp500-data load-universe [--file composicion.csv]        # composición histórica (por defecto la descarga)
    sp500-data prices-backfill --ticker AAPL                 # prueba con un valor
    sp500-data prices-backfill [--years 10]                  # todos los que estuvieron desde 2016 (~2-3 horas)
    sp500-data prices-update [--ticker AAPL]                 # incremental
    sp500-data benchmark-backfill [--years 10]               # SPY, referencia de comprar y mantener
    sp500-data status                                        # cobertura: qué parte del índice tiene precios
    sp500-data find-symbol "berkshire"                       # busca el símbolo en IB
    sp500-data set-symbol --ticker BRK.B --ib-symbol "BRK B" # corrige el símbolo de IB de un valor
    sp500-data momentum-now                                  # cartera de la estrategia M (momentum 6-1)
    sp500-data momentum-orders --capital 5400 [--fractions] [--holdings cartera.csv]  # órdenes (USD)
"""

from __future__ import annotations

import argparse

from .. import config, storage
from . import data, strategies

COMMAND_GROUPS = (data, strategies)


def build_parser() -> tuple[argparse.ArgumentParser, dict]:
    parser = argparse.ArgumentParser(
        prog="sp500-data", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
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
