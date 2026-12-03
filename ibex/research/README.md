# Scripts de investigación

Con estos scripts se compararon las estrategias del 2 y 3 de diciembre de 2026 (ver `docs/investigacion.md` y
`CLAUDE.md`). No forman parte del paquete `ibex_data`: son de solo lectura, trabajan sobre una **copia** de la base
de datos y necesitan `numpy` (`pip install -e ".[research]"`).

| Script | Qué hace | Uso |
|---|---|---|
| `analisis_a.py` | Riesgo de la estrategia A, con y sin stop del 8 %, y entradas al azar | `python research/analisis_a.py copia.db` |
| `comparar.py` | Momentum, media 200, baja volatilidad, RSI(2) frente a comprar y mantener | `python research/comparar.py copia.db` |
| `indicadores.py` | Ichimoku, Bollinger y Supertrend | `python research/indicadores.py copia.db` |
| `divisas.py` | Divisas: correlación, poder predictivo y filtros sobre el momentum | `python research/divisas.py copia.db` |
| `relaciones.py` | Materias primas y divisas frente a las 35 acciones; modelo walk-forward | `python research/relaciones.py copia.db src` (necesita `trading_core` instalado) |
| `laboratorio.py` | Laboratorio de 25 estrategias con Sharpe deflactado; volumen frente a materias y divisas | `python research/laboratorio.py copia.db` |
| `libros.py` | 15 estrategias de los libros (Kaufman, Elder, Liu, Hilpisch) junto a las 25 anteriores | `python research/libros.py copia.db` |

`divisas.py` reutiliza `indicadores.py` y `libros.py` reutiliza `laboratorio.py`: deben estar en la misma carpeta.
Convenciones comunes: decisión al cierre de t, se opera al cierre de t+1; costes 0,1 % por lado; 2018-2021 para
elegir y 2022-2026 para validar.
