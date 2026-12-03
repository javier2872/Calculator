# Arquitectura de forex-data

```
IB (IDEALPRO, MIDPOINT) ─┐                                   ┌─ market.py ── strategies/ ─┐
FRED (tipos, inflación) ─┼─ trading_core.sources ─ storage/ ─┤  (monedas,     engine      ├─ cli/ (forex-data)
CSV ─────────────────────┘   (compartido)          (SQLite)  │   cruces,      catalog     │
                                                             │   carry)       lab         │
```

- **`storage/`**: `schema.sql` (monedas, pares, precios diarios, series de tipos e inflación, registro de descargas)
  y funciones para cargar referencias y guardar datos.
- **`market.py`**: une los pares en las fechas comunes, calcula el valor de cada moneda en la de referencia (USD)
  recorriendo los pares disponibles, cualquier cruce, y los tipos e inflación conocidos cada día (las series
  mensuales se usan dos meses después del inicio del mes; las trimestrales, cuatro).
- **`strategies/engine.py`**: simulación con la misma convención que el Ibex (decisión al cierre de t, ejecución al
  cierre de t+1, cuenta desde t+2), coste por par y **carry** diario (tipo de la base − tipo de la quote).
- **`strategies/catalog.py`**: 24 estrategias con parámetros estándar: tendencia, reversión y osciladores por par
  (indicadores de `trading_core`), y rankings entre monedas (momentum, reversión, carry, carry + momentum, valor).
- **`strategies/lab.py`**: evalúa el catálogo (antes/después de 2022, Sharpe deflactado, costes ×2,5).
- **`cli/`**: `data` (descargas e importaciones) y `research` (laboratorio y pesos actuales).

Código compartido con el proyecto del Ibex: `trading_core` (`../core`): indicadores, SQLite, IB, FRED, CSV y
métricas de backtest.
