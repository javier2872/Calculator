# sp500-research

Investigación de estrategias sobre las acciones del S&P 500, con la misma metodología que el proyecto del Ibex
(`../ibex`): reglas fijadas antes de mirar, elección con 2018-2021 y validación con 2022-2026, costes reales y
Sharpe deflactado. Usa el paquete común `trading_core` (`../core`).

**Diferencia clave con el Ibex:** se usa la composición **histórica** del índice (qué empresas estaban en cada
fecha), no solo las actuales, para no inflar los resultados con el sesgo de supervivencia.

## Instalación y datos

```powershell
pip install -e core -e "sp500[ib,dev]"    # desde la raíz del repositorio
cd sp500
sp500-data init-db
sp500-data load-universe                 # composición histórica (descarga de GitHub: fja05680/sp500)
sp500-data prices-backfill --ticker AAPL # prueba con un valor (IB Gateway paper abierto, puerto 4002)
sp500-data prices-backfill               # ~745 valores que estuvieron en el índice desde 2016 (2-3 horas)
sp500-data benchmark-backfill            # SPY
sp500-data status                        # cobertura
```

Los valores que ya no cotizan darán error en la descarga: es lo esperable (IB no tiene su histórico) y `status`
mide qué parte del índice queda cubierta. Si un valor **actual** no tiene precios, busca su símbolo con
`sp500-data find-symbol "nombre"` y corrígelo con `sp500-data set-symbol --ticker X --ib-symbol "Y"`.

## Estrategia M (momentum 6-1) en paper trading

Cada fin de mes, los 10 valores del índice que más subieron entre hace 6 meses y hace 1 mes, al 10 % cada uno.
No pasó el Sharpe deflactado del laboratorio: se sigue en paper trading, sin dinero real.

```powershell
sp500-data prices-update                     # el último día del mes, tras el cierre
sp500-data momentum-now                      # cartera que toca
sp500-data momentum-orders --capital 5400 --fractions --holdings cartera.csv   # órdenes (USD; CSV ticker,shares)
```

De vez en cuando, `sp500-data load-universe` para actualizar la composición del índice (la fuente va unos meses
por detrás). Las órdenes se introducen a mano en TWS al día siguiente de la decisión.

Ejecuta los comandos desde la carpeta `sp500` (la base es `data/sp500_data.db`, que no se sube a GitHub).

## Estructura

```
sp500/
  src/sp500_data/   paquete: config, storage (SQLite), universe (composición y cobertura), strategies, cli
  tests/            pruebas sin conexión (IB simulado)
  research/         scripts de investigación (sobre copias de la base)
  data/             base de datos local
```

## Fuentes

- Composición histórica: [fja05680/sp500](https://github.com/fja05680/sp500) (licencia MIT), archivo
  `sp500_ticker_start_end.csv`.
- Precios: Interactive Brokers, serie `ADJUSTED_LAST` (ajustada por dividendos y splits), en dólares.

Investigación con datos históricos, no una recomendación de inversión.
