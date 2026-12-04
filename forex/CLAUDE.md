# Bitácora del proyecto forex-research

Registro de hallazgos, decisiones y próximos pasos. Normas comunes en `../CLAUDE.md`.

## Estado actual (2026-12-04, versión 0.1.1)

- Proyecto creado en `forex/` del repo Calculator; usa `trading_core` (`../core`).
- Código completo y probado (tests con datos simulados y prueba de integración con los cruces del euro del Ibex),
  pero **la base de datos del G10 aún no existe**: Javier tiene que ejecutar en su PC `load-reference`,
  `macro-update` (FRED) y `fx-backfill` (IB).
- 2026-12-04: Javier ejecutó `init-db`, `load-reference` y `macro-update`. Los 10 tipos `IR3TIB01xxM156N`
  funcionan. La inflación `CPALTT01...` daba 404: sustituida (ver CHANGELOG 0.1.1). Hay que repetir
  `load-reference` y `macro-update`. Los precios de IB (`fx-backfill`) aún no están descargados.
- Inflación de GBP, JPY, CAD, AUD y NZD congelada en 2025 en FRED: la estrategia de valor solo usa USD, EUR, CHF,
  NOK y SEK desde finales de 2025 (regla de antigüedad de `config.py`). Detalle en `docs/investigacion.md`.

### Pendientes (en orden)

1. Javier repite `forex-data load-reference` y `forex-data macro-update`; comprobar que las 20 series salen `[ok]`.
2. Commit y push de la versión 0.1.1: los cambios están en el PC de Javier, sin subir a GitHub.
3. Descargar los precios del G10 desde IB (`forex-data fx-backfill`; primero probar con `--pair EURUSD`).
4. Con los datos completos: `forex-data lab` sobre una COPIA de `data/fx_data.db`, analizar carry,
   carry + momentum y valor, y comprobar la hipótesis de la libra.

## Cómo retomar el trabajo

1. Leer esta bitácora y `docs/investigacion.md`.
2. Trabajar sobre una COPIA de `data/fx_data.db`. Comandos: `forex-data status`, `lab`, `positions`.
3. Desde la nube no hay acceso a IB ni a FRED: las descargas las ejecuta Javier.

## Historial de sesiones

- 2026-12-03 · Primer análisis con 5 monedas (scripts en `research/`): tendencia pierde, reversión gana un poco,
  carry EUR/USD el más estable; nada supera el listón de la suerte. Hipótesis de la libra tras subidas del Ibex.
  Creado el paquete `forex_data` (G10, carry, valor, 24 estrategias, laboratorio).
- 2026-12-04 · Inflación: códigos FRED nuevos y regla de series caducadas (versión 0.1.1). El primer `fx-backfill`
  falló al guardar ("type 'decimal.Decimal' is not supported"): IB devuelve precios `Decimal`. Arreglado en `core`
  (`ibkr.py` los convierte a float); pendiente de que Javier lo confirme con `fx-backfill --pair EURUSD`.

## Decisiones

- 2026-12-03 · Universo: G10 sin CNH (se puede añadir con una línea en cada CSV).
- 2026-12-03 · Tipos: interbancario a 3 meses de la OCDE para todas las monedas (misma definición, comparables).
- 2026-12-03 · Datos mensuales con 2 meses de retraso y trimestrales con 4, para no usar datos no publicados.
- 2026-12-04 · Una serie que deja de actualizarse se descarta: inflación tras 6 meses sin dato nuevo, tipos tras 12.
- 2026-12-03 · Misma metodología que el Ibex: parámetros estándar, 2018-2021 para elegir, 2022-2026 para validar,
  Sharpe deflactado.

## Próximos pasos

1. Descargar los datos del G10 y ejecutar `forex-data lab`.
2. Analizar carry, carry + momentum y valor, que son las estrategias con más respaldo académico en divisas.
3. Confirmar o descartar la hipótesis de la libra con el G10.
4. Si alguna estrategia se sostiene, implementarla como estrategia principal (como la B del Ibex) y probarla en paper.

## Pendientes y avisos

- El carry de IB real (swaps) puede diferir del diferencial de tipos interbancarios; el coste por par es una
  estimación (`fx_pairs.csv`).
- En divisas suele usarse apalancamiento: las rentabilidades del laboratorio son sin apalancar (comparar por Sharpe).
- Fuera del `.venv` de Javier (sin `ib_async`), 2 tests de `core/tests/test_sources.py` fallan al importarlo; en
  su PC y en la CI pasan. `ruff format --check` marca `ibex/README.md` con versiones nuevas de ruff (sin arreglar).
