# Historial de cambios

## [0.3.0] - 2026-12-07

### Añadido
- `IBKRSource`: parámetros `currency` (EUR por defecto; USD para EE. UU.) y `adjusted_only` (solo la serie
  ADJUSTED_LAST: una petición por valor en lugar de una por año, para descargar ~750 valores del S&P 500 en
  unas 2-3 horas en vez de ~25). Con `primary_exchange` vacío, IB elige la bolsa (SMART). El Ibex no cambia.

## [0.2.0] - 2026-12-07

### Añadido
- `IBKRFxSource.fetch_hourly`: velas de 1 hora de divisas en UTC, por tramos (30 días por defecto). Precios
  MIDPOINT y spread medio de cada hora a partir de las velas BID_ASK (ask medio − bid medio).

### Cambiado
- Los precios de IB se convierten a float (IB puede devolver `Decimal`, que SQLite no guarda).

## [0.1.0] - 2026-12-03

### Añadido
- Paquete compartido creado a partir de ibex-research: `indicators`, `db`, `sources` (IB, FRED, MetalCharts, CSV,
  HTTP) y `backtest` (con el Sharpe deflactado de Bailey y López de Prado).
