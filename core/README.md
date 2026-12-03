# trading_core

Código compartido por los proyectos del repositorio Calculator (`ibex/`, `forex/`). Solo usa la biblioteca estándar
de Python (la conexión con Interactive Brokers necesita el extra `ib`).

| Módulo | Contenido |
|---|---|
| `indicators` | EMA, MACD, RSI (Wilder) y media móvil simple; causales (el valor de t solo usa datos hasta t) |
| `db` | Conexión SQLite (filas por nombre, claves foráneas, WAL) y utilidades de fechas y textos |
| `sources` | Interactive Brokers (acciones y divisas), FRED, MetalCharts, CSV y descargas HTTP |
| `backtest` | Rentabilidad anual, Sharpe, caída máxima, rentabilidad en una ventana y Sharpe deflactado |

```powershell
pip install -e "core[ib,dev]"
cd core; pytest
```

Un cambio aquí afecta a todos los proyectos: después de tocarlo hay que pasar los tests de `core`, `ibex` y `forex`.
