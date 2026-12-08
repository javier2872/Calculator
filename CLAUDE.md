# Bitácora general del repositorio Calculator

Índice de proyectos y normas comunes. Cada proyecto tiene su propia bitácora con el detalle.

## Proyectos

- `core/` · trading_core, código compartido (indicadores, SQLite, fuentes, métricas). Un cambio aquí obliga a pasar
  los tests de todos los proyectos.
- `ibex/` · ibex-research: ver `ibex/CLAUDE.md`.
- `forex/` · forex-research: ver `forex/CLAUDE.md`. **Aparcado desde el 2026-12-07** (no hay estrategia válida).
- `sp500/` · sp500-research: ver `sp500/CLAUDE.md`. Creado el 2026-12-07 (S&P 500 con la metodología del Ibex).

## Entorno de trabajo

- El repositorio está clonado en el PC de Javier en `C:\Projectos\Trading\Calculator`, con su `.venv` en la raíz.
  La carpeta antigua `ibex-research` ya no existe (desde el 2026-12-04).
- Los cambios se hacen directamente en esa carpeta. Antes de empezar, revisar `git status` y `git log` por si hay
  cambios sin subir.
- El commit y el push los hace Javier, o Claude si él lo pide.
- Las descargas de IB y FRED las ejecuta Javier: desde la nube no hay acceso.

## Normas comunes

- Antes de cambiar cualquier archivo: explicar a Javier qué se cambia y esperar su ok.
- Las reglas de una estrategia se fijan antes de mirar resultados; una variante es una versión nueva.
- Investigación sobre COPIAS de las bases de datos; las bases (`*/data/*.db`) no se suben a GitHub.
- Para refactorizar sin cambiar resultados: guardar antes la salida de los comandos sobre una copia de la base de
  datos y compararla después.
- Antes de cada commit: ruff, ruff format, mypy y pytest en el proyecto tocado (la CI hace lo mismo en cada push).
- Cada commit lleva una descripción que explica qué se ha hecho y por qué. Si el cambio afecta al estado, las
  decisiones o los pendientes de un proyecto, se actualiza su bitácora en el mismo commit.

## Historial

- 2026-12-03 · El repositorio pasa a tener varios proyectos: ibex-research se mueve a `ibex/` (con `git mv`, mismo
  historial). Antes estaba en la raíz. Después, el código común pasa a `core/` (paquete `trading_core`) y se crea
  el proyecto `forex/` (forex-research).
- 2026-12-04 · `core`: los precios de IB se convierten a float (IB puede devolver `Decimal`, que SQLite no guarda;
  hacía fallar `forex-data fx-backfill`). Resultados del Ibex sin cambios (tests golden).
- 2026-12-07 · `core` 0.2.0: velas de 1 hora de divisas desde IB (`fetch_hourly`) para el laboratorio horario de
  forex. Tests de los tres proyectos en verde.
- 2026-12-07 · forex 0.5.0: laboratorio por horas con costes reales de IB. Las 4 estrategias intradía pierden
  dinero, incluso con órdenes de 25.000 USD; forex por horas descartado.
- 2026-12-07 · forex 0.6.0: laboratorio por horas con 26 estrategias (RSI, MACD, Ichimoku, velas, carry y
  combinaciones). Solo el carry gana con costes reales; lo que opera a menudo pierde.
- 2026-12-07 · forex 0.7.0: soportes y resistencias (pivotes, horizontales, Fibonacci, números redondos) en diario
  y por horas. Ninguna funciona; el carry sigue siendo lo único que gana con costes.
- 2026-12-07 · Forex aparcado: tras 74 estrategias y el análisis de ciclos, solo el carry gana con costes y sin
  significación. Siguiente proyecto: S&P 500, con la metodología del Ibex.
- 2026-12-07 · Proyecto `sp500/` (0.1.0): composición histórica del S&P 500, precios ajustados de IB y carpeta
  `research/`. `core` 0.3.0: `IBKRSource` admite moneda (USD) y descarga solo ajustada.
- 2026-12-07 · sp500 0.2.0: laboratorio de 20 estrategias con la composición histórica, costes de IB para EE. UU.
  y resultado en euros. Ninguna supera de forma convincente a comprar y mantener SPY; la estrategia B del Ibex no
  funciona en el S&P 500.
- 2026-12-08 · sp500 0.3.0: estrategia M (momentum 6-1) en paper trading, con los comandos `momentum-now` y
  `momentum-orders`. El Ibex sigue con la estrategia B en paper.
