# Scripts de investigación (forex)

Primer análisis de divisas (3 de diciembre de 2026), hecho con los cuatro cruces del euro de la base de datos del
proyecto del Ibex (`ibex/data/market_data.db`), antes de tener los datos del G10. Son de solo lectura, trabajan
sobre una **copia** de esa base de datos y necesitan `numpy`.

| Script | Qué hace | Uso |
|---|---|---|
| `lab_fx.py` | 23 estrategias sobre 10 pares formados con EUR, USD, GBP, JPY y CNH (tendencia, reversión, osciladores, rankings entre monedas y carry EUR/USD), Sharpe deflactado | `python research/lab_fx.py copia_ibex.db` |
| `velas_ibex.py` | Hipótesis "velas al revés" (de forex 0.2.0) probada en las 35 acciones del Ibex: 5 patrones en sentido clásico e invertido, con las reglas fijadas antes en `velas_ibex_reglas.md`. Necesita `core/src` y `forex/src` en el `PYTHONPATH` (2026-12-04: rechazada) | `python research/velas_ibex.py copia_ibex.db` |
| `relaciones_fx.py` | Correlación de cada par con el Ibex, el Brent, el oro, el gas y el diferencial BCE − Fed, y si anticipan el mes siguiente | `python research/relaciones_fx.py copia_ibex.db` |

Con los datos del G10 cargados, el equivalente dentro del paquete es `forex-data lab`.
