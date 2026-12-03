# Bitácora del proyecto forex-research

Registro de hallazgos, decisiones y próximos pasos. Normas comunes en `../CLAUDE.md`.

## Estado actual (2026-12-03, versión 0.1.0)

- Proyecto creado en `forex/` del repo Calculator; usa `trading_core` (`../core`).
- Código completo y probado (tests con datos simulados y prueba de integración con los cruces del euro del Ibex),
  pero **la base de datos del G10 aún no existe**: Javier tiene que ejecutar en su PC `load-reference`,
  `macro-update` (FRED) y `fx-backfill` (IB).
- Series de FRED por verificar en real: tipos `IR3TIB01xxM156N` (comprobadas en la web las de CHF, JPY y SEK; algunas
  llegan con meses de retraso) e inflación (`CPALTT01xx...` y `CP0000EZ19M086NEST`). Si alguna falla, `macro-update`
  lo indica y sigue; se cambia el código en `data/reference/currencies.csv`.

## Cómo retomar el trabajo

1. Leer esta bitácora y `docs/investigacion.md`.
2. Trabajar sobre una COPIA de `data/fx_data.db`. Comandos: `forex-data status`, `lab`, `positions`.
3. Desde la nube no hay acceso a IB ni a FRED: las descargas las ejecuta Javier.

## Historial de sesiones

- 2026-12-03 · Primer análisis con 5 monedas (scripts en `research/`): tendencia pierde, reversión gana un poco,
  carry EUR/USD el más estable; nada supera el listón de la suerte. Hipótesis de la libra tras subidas del Ibex.
  Creado el paquete `forex_data` (G10, carry, valor, 24 estrategias, laboratorio).

## Decisiones

- 2026-12-03 · Universo: G10 sin CNH (se puede añadir con una línea en cada CSV).
- 2026-12-03 · Tipos: interbancario a 3 meses de la OCDE para todas las monedas (misma definición, comparables).
- 2026-12-03 · Datos mensuales con 2 meses de retraso y trimestrales con 4, para no usar datos no publicados.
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
