# Bitácora del proyecto sp500-research

Registro de hallazgos, decisiones y próximos pasos. Normas comunes en `../CLAUDE.md`.

## Estado actual (2026-12-07, versión 0.1.0)

- Proyecto creado el 2026-12-07 tras aparcar forex: analizar el S&P 500 como se hizo con el Ibex.
- **Fase 1 hecha:** estructura del proyecto, composición histórica (`load-universe`), descarga de precios
  ajustados de IB (`prices-backfill`), referencia SPY, `status` con la cobertura y carpeta `research/`.
- Comprobado con el archivo real de la composición (septiembre de 2026): 1.209 valores y 1.262 periodos; 503
  actuales; 745 estuvieron en el índice en algún momento desde 2016 (242 de ellos ya salieron). Último cambio
  registrado: 2026-08-18 (la fuente puede ir unos meses por detrás).
- **Fase 2 hecha (2026-12-07, Javier):** precios de 606 de 745 valores (1.436.704 filas, 2016-12-07 →
  2026-12-07) y SPY (2.513 sesiones). **Cobertura: 89,0 % de los días-valor dentro del índice.** Sin precios:
  134 que salieron (ya no cotizan) y 5 actuales (AES, KVUE, PSKY, TECH, WBD), que se dejan fuera por decisión de
  Javier. 23 tickers sospechosos (reutilizados por otra empresa: FB, GME, EMC...), sin efecto porque solo se usa
  cada valor mientras estuvo en el índice.

### Pendientes (en orden)

1. **Fase 3 (Claude):** laboratorio como en el Ibex, en `research/`, sobre una copia de la base.
2. El mensaje de error de símbolo desconocido de `core` (`ibkr.py`) nombra `ibex-data find-symbol`: hacerlo
   genérico.

## Cómo retomar el trabajo

1. Leer esta bitácora y la del Ibex (`../ibex/CLAUDE.md`, metodología y estrategia B).
2. Trabajar sobre una COPIA de `data/sp500_data.db`.
3. Desde la nube no hay acceso a IB: las descargas las ejecuta Javier.

## Historial de sesiones

- 2026-12-07 · Proyecto creado (versión 0.1.0, `trading_core` 0.3.0). `core` añade a `IBKRSource` la moneda
  (USD) y la descarga solo ajustada (una petición por valor: ~2,5 horas en lugar de ~25 con la serie sin ajustar
  año a año). Tests: sp500 8 (cobertura 91 %), core 26, ibex 78 y forex 64, todos en verde.

## Decisiones

- 2026-12-07 · Composición histórica del índice (opción recomendada, elegida por Javier) en lugar de solo las
  empresas actuales: un valor solo cuenta mientras estuvo en el índice. Fuente: fja05680/sp500 (licencia MIT).
- 2026-12-07 · Universo de descarga: los valores que estuvieron en el índice en algún momento desde 2016-01-01.
- 2026-12-07 · Javier decide dejar fuera los 5 valores actuales sin precios (AES, KVUE, PSKY, TECH, WBD; IB no
  los reconoce sin indicar la bolsa). Si se quieren añadir: `set-symbol --ticker X --ib-symbol "X@NYSE"` (o
  NASDAQ) y `prices-backfill --ticker X`.
- 2026-12-07 · Precios solo ajustados (ADJUSTED_LAST de IB): es lo que usan las estrategias; el último cierre
  ajustado coincide con el real. Sin precios sin ajustar ni datos de calidad de una segunda fuente por ahora.
- Metodología (la del Ibex): reglas antes de mirar, 2018-2021 para elegir y 2022-2026 para validar, Sharpe
  deflactado con todas las pruebas, costes reales de IB para acciones de EE. UU., y efecto del EUR/USD aparte.

## Próximos pasos

1. Fase 3: laboratorio con las ~40 estrategias del Ibex (comprar y mantener SPY, momentum 12-1, filtro de media
   200, control de volatilidad, estrategia B adaptada, reversión, osciladores...), costes de IB para EE. UU.
   (comisión por acción con mínimo por orden) y resultado en euros.

## Pendientes y avisos

- Supervivencia, aún parcial: IB no suele tener el histórico de los valores que ya no cotizan. Cobertura medida
  con `status`: 89,0 % de los días-valor dentro del índice (2026-12-07). Los que salieron por quiebra o hundimiento son los que más
  faltan, así que los resultados pueden seguir algo inflados.
- Tickers reutilizados por otra empresa: se marcan como sospechosos y no deben usarse fuera de su periodo.
- Cambios de ticker (p. ej. FB → META) aparecen como dos valores; IB solo reconoce el actual, así que el periodo
  con el ticker antiguo puede quedar sin precio.
