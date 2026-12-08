# Historial de cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones con
[versionado semántico](https://semver.org/lang/es/).

## [0.3.0] - 2026-12-08

### Añadido
- Estrategia M (momentum 6-1) versión 1.0 para paper trading, con las reglas del laboratorio sin cambios: cada fin
  de mes, los 10 valores del S&P 500 (composición de esa fecha) que más subieron entre hace 126 y hace 21
  sesiones, al 10 % cada uno; siempre invertida; un valor que sale del índice a mitad de mes se vende.
  (`strategies/momentum.py`, sin numpy). Comprobado con la base real: elige los mismos valores que
  `research/laboratorio.py` en los 120 fines de mes de 2016-12 a 2026-11.
- `momentum-now`: cartera de la última decisión de fin de mes, con la subida de cada valor.
- `momentum-orders --capital USD [--fractions] [--holdings cartera.csv]`: acciones a comprar y vender (adaptado de
  `strategy-b-orders` del Ibex). Con `--fractions`, fracciones de acción con 4 decimales (IB las admite en acciones
  de EE. UU. si la cuenta tiene el permiso); sin él, acciones enteras y aviso de los valores que no caben.
- Configuración `STRATEGY_M`, `EXCLUDED_TICKERS` (PARA) y `ORDERS_MIN_AMOUNT` (200 USD).

## [0.2.0] - 2026-12-07

### Añadido
- `research/laboratorio.py`: laboratorio de estrategias del S&P 500 (fase 3), con las reglas del Ibex fijadas antes
  de ver resultados. 20 estrategias (tendencia, reversión, volumen, rankings, filtros y estrategia B) más dos
  referencias (SPY y S&P 500 a partes iguales). Universo con la composición histórica (un valor solo cuenta
  mientras está en el índice), ejecución al cierre del día siguiente, costes de IB para EE. UU. (0,005 USD por
  acción, mínimo 1 USD, máximo 1 %, más 2 pb de spread) con 5.000 €, resultado en dólares y en euros (EUR/USD de
  la base de forex), elección 2018-2021, validación 2022-2026 y Sharpe deflactado.
- Corrección de datos en el laboratorio: se excluye PARA (IB devolvió precios de otro contrato) y se anulan tres
  saltos falsos de un día por splits mal ajustados (CMCSA 2017, RJF 2021).

### Resultado
- Ninguna estrategia supera de forma convincente a comprar y mantener SPY (Sharpe 0,76; 13,5 % anual en USD). La
  mejor, momentum 6-1, gana más (18,8 % anual) con más riesgo (Sharpe 0,67, caída máxima −40 %) y solo un 88 % de
  probabilidad de no ser suerte. La estrategia B del Ibex no funciona aquí (1,0 % anual). Las estrategias técnicas
  valor a valor las hunden los costes con 5.000 €.

## [0.1.0] - 2026-12-07

### Añadido
- Proyecto `sp500/` (sp500-research) en el repositorio Calculator, sobre `trading_core` 0.3.0.
- Composición histórica del S&P 500 (`load-universe`): entradas y salidas del índice desde el repositorio público
  fja05680/sp500 (licencia MIT), o desde un CSV local. Tabla `index_membership` para evitar el sesgo de
  supervivencia; símbolos de IB a partir del ticker (BRK.B → "BRK B").
- Precios ajustados desde IB (`prices-backfill`, `prices-update`): solo la serie ADJUSTED_LAST, una petición por
  valor (unas 2-3 horas para ~745 valores); un valor que falla no detiene al resto.
- Referencia SPY (`benchmark-backfill`).
- `status` con la cobertura: qué parte de los días dentro del índice tiene precio, valores actuales sin precio
  (revisar con `find-symbol` y `set-symbol`) y valores sospechosos (precios que empiezan después de salir del
  índice: quizá otra empresa con el mismo ticker).
- Carpeta `research/` para los scripts de investigación.
