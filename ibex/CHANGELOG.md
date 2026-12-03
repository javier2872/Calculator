# Historial de cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones con
[versionado semántico](https://semver.org/lang/es/).

## [0.3.0] - 2026-12-03

### Cambiado
- Código reorganizado en paquetes sin cambiar el comportamiento: `cli/` (un archivo por tema y tabla de comandos),
  `sources/` (una fuente por archivo), `storage/` (esquema en `schema.sql` y funciones por tema) y `strategies/`
  (estrategias A y B). Comprobado con las salidas de 19 comandos y el contenido de 20 tablas, idénticos.
- La media móvil de la estrategia B pasa a `indicators.sma`.
- Código formateado con ruff; anotaciones de tipos para que mypy pase sin errores.

### Añadido
- Configuración de ruff, mypy, pytest y cobertura en `pyproject.toml`; versión única en `ibex_data.__version__`.
- `.pre-commit-config.yaml`, `.editorconfig`, `.gitattributes` y CI en GitHub Actions (Windows y Linux, Python
  3.10 y 3.12).
- `docs/` (arquitectura e investigación) y `research/` (scripts de la comparación de estrategias).

### Quitado
- Líneas de Java del `.gitignore` y la sección "Mas info" desactualizada del README.

## [0.2.0] - 2026-12-03

### Añadido
- Estrategia B: momentum 12-1 + filtro del Ibex + control de volatilidad (`run-strategy-b`, `strategy-b-report`,
  `strategy-b-now`; tablas `portfolio_targets` y `portfolio_daily`).
- Series macro de petróleo (Brent, WTI) y gas (Henry Hub, Europa) desde FRED, y oro desde MetalCharts.
- Bitácora `CLAUDE.md`.

## [0.1.0] - 2026-12-02

### Añadido
- Capa de datos: Interactive Brokers, Yahoo, FRED y CSV; serie consolidada `prices_best`; controles de calidad.
- Estrategia A "tendencia confirmada" (MACD + RSI) con evaluación de señales y operaciones.
