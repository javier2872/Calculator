# Bitácora del proyecto forex-research

Registro de hallazgos, decisiones y próximos pasos. Normas comunes en `../CLAUDE.md`.

## Estado actual (2026-12-07, versión 0.5.0)

- Proyecto creado en `forex/` del repo Calculator; usa `trading_core` (`../core`).
- **Datos completos desde el 2026-12-04** en `data/fx_data.db` (PC de Javier):
  - Precios IB (`fx-backfill`): los 9 pares del G10, 2.594 días cada uno, del 2016-12-05 al 2026-12-04.
  - FRED (`macro-update`): las 20 series. Tipos al día (EUR y GBP hasta 2026-01). IPC al día en USD, EUR, CHF,
    NOK y SEK; congelado en GBP y CAD (2025-03), AUD y NZD (2025-01) y JPY (2021-06).
- Por la regla de antigüedad de `config.py`, la estrategia de valor solo usa USD, EUR, CHF, NOK y SEK en los
  periodos recientes (JPY desde finales de 2021). Detalle en `docs/investigacion.md`.

- **Laboratorio G10 (2026-12-04): ninguna estrategia supera el listón de la suerte.** Catálogo versión 3 con 38
  estrategias (24 + 10 de velas + 4 de libros): listón 0,73; la mejor, carry por pares, Sharpe 0,52 (26 %).
  Con 5.000 € desde enero de 2018 (sin apalancar, con costes): carry por pares 6.201 €, carry GARCH 6.311 €.
  Detalle en "Historial de sesiones".

- **Laboratorio por horas (2026-12-07): las 4 estrategias PIERDEN con costes reales**, también con órdenes de
  25.000 USD. Sin costes, la mejor tiene Sharpe 0,24 (10 %): la ventaja bruta es menor que lo que cuesta operar.
  Datos horarios en `fx_hourly`: 9 pares, 2021-12-07 → 2026-12-07 (unas 31.100 horas por par). Detalle en
  "Historial de sesiones". Forex por horas descartado (ver "Decisiones").

### Pendientes (en orden)

1. Decidir con Javier el siguiente paso (ver "Próximos pasos"): en forex no hay estrategia candidata ni diaria ni
   por horas; la estrategia B del Ibex sigue en paper trading.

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
  (`ibkr.py` los convierte a float); confirmado: descarga completa de los 9 pares.
- 2026-12-04 · Primer `forex-data lab` con el G10 (copia de la base; evaluado 2018-2026, elección antes de 2022):
  - Carry (tipos altos frente a bajos): la mejor. 1,2 % anual, vol. 2,8 %, Sharpe 0,45 (0,30 antes de 2022 y 0,57
    después), caída máx. −4,8 %, probabilidad real 35 %. Con control de volatilidad al 10 %: 3,1 % anual,
    Sharpe 0,42, caída −13,5 %. Aguanta costes ×2,5 (Sharpe 0,44).
  - Reversión entre monedas a 1 mes: Sharpe 0,36 (26 %). Valor (PPA): 0,20, peor después de 2022 (0,51 → 0,20).
    Carry + momentum: 0,19 (negativo antes de 2022). Tendencia y momentum: todas en torno a 0 o negativas.
  - Hipótesis de la libra NO confirmada (Ibex a partes iguales, rentabilidad mensual, libra al mes siguiente):
    pendiente con GBP/USD t = −0,44 y con GBP frente al resto del G10 t = −0,82 (−0,22 en 2017-2021, −1,36 en
    2022-2026). Mismo signo que la hipótesis, pero sin significación; el t = −2,5 del primer análisis no se repite.
- 2026-12-04 · Velas japonesas (versión 0.2.0, catálogo 2). Reglas de Kaufman (*Trading Systems and Methods*,
  cap. 3) fijadas antes de probar; martillo con la definición habitual (mecha ≥ 2 cuerpos, la otra ≤ 10 % del
  rango, tras 5 días). Patrones de giro mantenidos 5 días. Con 34 estrategias el listón sube de 0,57 a 0,73:
  - Velas solas, todas en negativo o en cero: estrellas −0,03, martillo −0,15, envolvente −0,34, momentum de
    cuerpos −0,68, Qstick −0,81 (−34 % de caída máx.).
  - Velas + carry: ninguna mejora el carry por pares sin filtro (referencia, Sharpe 0,52, 2,4 % anual,
    caída −7,7 %, 27 %). Filtro por momentum de cuerpos 0,47; alarma de velas 0,38; entrada por velas 0,16;
    filtro por Qstick −0,24.
  - Que Qstick y momentum de cuerpos pierdan tanto apunta a que en divisas las velas funcionan al revés
    (reversión). NO se puede probar invirtiéndolas con estos mismos datos (sería ajustar a lo ya visto):
    hipótesis para comprobar en otro mercado (Ibex) o con datos nuevos.
- 2026-12-07 · Javier quiere probar forex por horas (y preguntó por tic: descartado, ver "Decisiones"). Fase 1:
  `core` 0.2.0 con `fetch_hourly` (MIDPOINT + BID_ASK de IB, UTC, tramos de 30 días) y forex 0.4.0 con la tabla
  `fx_hourly` y los comandos `fx-backfill-hourly` y `fx-update-hourly`. Tests: core 24, ibex 78, forex 38.
- 2026-12-07 · Fase 2 (Javier): `fx-backfill-hourly` sin errores, 279.875 velas (9 pares, 5 años). Calidad: sin
  velas incoherentes ni huecos salvo festivos; spread mediano EUR/USD 0,19 pb, resto de principales 0,3-0,7 pb,
  NOK y SEK 2,6-3 pb (12-14 pb a las 22:00 UTC, el cambio de día).
- 2026-12-07 · Fase 3: laboratorio por horas (versión 0.5.0, `lab-hourly`, copia de la base; elección hasta
  2024-06-09 y validación después; listón con 42 pruebas). Sharpe con costes / sin costes:
  - Con 5.000 € sin apalancar (~600 USD por par): pérdidas enormes. El mínimo de 2 USD por orden es ~33 pb:
    cruce 20/100 h −4,9 (5.000 € → 747 €), hora extrema −12,2, ruptura de Londres −22,2, Bollinger −28,5
    (costes del 30 % al 170 % del capital al año; entre 750 y 4.400 órdenes al año).
  - Con 25.000 USD por par (sin lote impar): todas negativas, de −0,93 a −1,36 (costes del 2 al 7 % al año).
  - Sin costes (diagnóstico): ruptura de Londres 0,24, Bollinger 0,22, hora extrema 0,21, cruce −0,61; ninguna
    estable antes y después de 2024 ni significativa (probabilidad real ≤ 10 %).
  - Conclusión: por horas, la ventaja bruta (≈ 0,3-0,8 % al año) es mucho menor que lo que cuesta operar.
- 2026-12-04 · Hipótesis de las velas al revés probada en el Ibex (prueba independiente; reglas fijadas antes en
  `research/velas_ibex_reglas.md`, script `research/velas_ibex.py`): **rechazada**. Con costes, Qstick invertido
  Sharpe −1,35 y momentum de cuerpos invertido −0,54, negativos antes y después de 2022. Sin costes, en el Ibex
  el sentido clásico sale algo mejor que el invertido (lo contrario que en divisas). Las velas se descartan.
  Javier prefiere centrarse en forex, no en el Ibex.
- 2026-12-04 · Libros que faltaban (versión 0.3.0, catálogo 3). *Quantitative Finance* es matemática de
  derivados sin reglas aplicables; de Liu y Kissell se probaron 4 estrategias con las reglas de los libros:
  - Carry con control de volatilidad GARCH (Kissell): Sharpe 0,37 (0,17 antes de 2022 y 0,52 después), 2,6 %
    anual, caída −13,0 %. No mejora el control de volatilidad simple (0,42).
  - Pairs trading con cointegración (Liu; AUD/NZD, NOK/SEK, EUR/CHF, CAD/NOK, AUD/CAD; z ±2 entrada, ±1 salida):
    Sharpe 0,17, pero casi no opera: las parejas solo están cointegradas en el último año entre el 3 % y el 17 %
    del tiempo; 18 operaciones en 9 años. Inconcluso.
  - Cruce de medias 3/20: Sharpe 0,03. Momentum entre monedas de 6 meses: −0,40.
  - 5.000 € desde enero de 2018 hasta diciembre de 2026: carry GARCH 6.311 €, carry por pares 6.201 €, pairs
    trading 5.023 €, cruce 3/20 5.008 €, momentum 6 meses 4.449 €.

## Decisiones

- 2026-12-07 · Forex por horas: descartado con los datos. Con costes reales de IB pierden las 4 estrategias, con
  5.000 € y con 25.000 USD por par. Si se retoma, sería con otras reglas (versión nueva, sube el listón) y
  asumiendo que los costes son el obstáculo principal.
- 2026-12-07 · Operar a tic: descartado. Compite con firmas de alta frecuencia (latencia), el spread y la
  comisión mínima de IB superan la ganancia por operación, y el histórico de tics de IB es muy lento de bajar.
- 2026-12-07 · Laboratorio por horas, reglas fijadas ANTES de tener los datos:
  - Motor: decisión al cierre de la hora h, se opera en la hora siguiente; ~6.200 horas de mercado al año; carry
    solo si la posición sigue abierta en el cambio de día de las 17:00 de Nueva York.
  - Costes de IB: medio spread real de cada hora + comisión 0,2 pb con mínimo de 2 USD por orden + 1,5 pb si la
    orden es menor de 25.000 USD (lote impar). Escenarios: 5.000 € sin apalancar y órdenes de 25.000 USD.
  - Estrategias: (1) ruptura del rango 00-07 UTC entre 07 y 12 UTC, cierre a las 16 UTC; (2) reversión tras una
    hora mayor de 3 veces su volatilidad de 2 semanas, 4 horas; (3) Bollinger 20 h y 2 desviaciones, salida en la
    media; (4) cruce de medias de 20 y 100 horas, largo y corto.
  - Elección con la primera mitad del periodo y validación con la segunda; listón de la suerte con todas las
    pruebas de forex (38 + 4).
- 2026-12-03 · Universo: G10 sin CNH (se puede añadir con una línea en cada CSV).
- 2026-12-03 · Tipos: interbancario a 3 meses de la OCDE para todas las monedas (misma definición, comparables).
- 2026-12-03 · Datos mensuales con 2 meses de retraso y trimestrales con 4, para no usar datos no publicados.
- 2026-12-04 · Una serie que deja de actualizarse se descarta: inflación tras 6 meses sin dato nuevo, tipos tras 12.
- 2026-12-03 · Misma metodología que el Ibex: parámetros estándar, 2018-2021 para elegir, 2022-2026 para validar,
  Sharpe deflactado.

## Próximos pasos

Hecho hasta el 2026-12-07: datos del G10 (diarios y por horas), laboratorio diario (38 estrategias), libra, velas
(también en el Ibex), libros y laboratorio por horas (4 estrategias). Nada supera el listón. Opciones:

1. Carry como único candidato razonable: rentabilidad baja sin apalancamiento y sin significación estadística.
   Para darle valor haría falta más historia (FRED tiene tipos desde los años 90; IB solo da 10 años de precios).
2. Combinar carry de divisas con la estrategia B del Ibex como diversificación (comprobar la correlación).
3. Aparcar forex y seguir con el Ibex.
4. Pairs trading con más señales: la regla del libro (cointegración en el último año) casi nunca se cumple en
   divisas. Una versión nueva (p. ej., ventana más larga) sería otra prueba y subiría el listón.

## Pendientes y avisos

- El carry de IB real (swaps) puede diferir del diferencial de tipos interbancarios; el coste por par es una
  estimación (`fx_pairs.csv`).
- En divisas suele usarse apalancamiento: las rentabilidades del laboratorio son sin apalancar (comparar por Sharpe).
- Fuera del `.venv` de Javier (sin `ib_async`), 2 tests de `core/tests/test_sources.py` fallan al importarlo; en
  su PC y en la CI pasan. `ruff format --check` marca `ibex/README.md` con versiones nuevas de ruff (sin arreglar).
