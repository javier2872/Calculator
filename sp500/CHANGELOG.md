# Historial de cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones con
[versionado semántico](https://semver.org/lang/es/).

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
