# Bitácora general del repositorio Calculator

Índice de proyectos y normas comunes. Cada proyecto tiene su propia bitácora con el detalle.

## Proyectos

- `core/` · trading_core, código compartido (indicadores, SQLite, fuentes, métricas). Un cambio aquí obliga a pasar
  los tests de todos los proyectos.
- `ibex/` · ibex-research: ver `ibex/CLAUDE.md`.
- `forex/` · forex-research: ver `forex/CLAUDE.md`.

## Normas comunes

- Antes de cambiar cualquier archivo: explicar a Javier qué se cambia y esperar su ok.
- Las reglas de una estrategia se fijan antes de mirar resultados; una variante es una versión nueva.
- Investigación sobre COPIAS de las bases de datos; las bases (`*/data/*.db`) no se suben a GitHub.
- Para refactorizar sin cambiar resultados: guardar antes la salida de los comandos sobre una copia de la base de
  datos y compararla después.
- Antes de cada commit: ruff, ruff format, mypy y pytest en el proyecto tocado (la CI hace lo mismo en cada push).

## Historial

- 2026-12-03 · El repositorio pasa a tener varios proyectos: ibex-research se mueve a `ibex/` (con `git mv`, mismo
  historial). Antes estaba en la raíz. Después, el código común pasa a `core/` (paquete `trading_core`) y se crea
  el proyecto `forex/` (forex-research).
