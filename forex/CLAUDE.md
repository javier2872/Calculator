# Bitácora del proyecto forex-research

Registro de hallazgos, decisiones y próximos pasos. Normas comunes en `../CLAUDE.md`.

## Estado actual (2026-12-04, versión 0.2.0)

- Proyecto creado en `forex/` del repo Calculator; usa `trading_core` (`../core`).
- **Datos completos desde el 2026-12-04** en `data/fx_data.db` (PC de Javier):
  - Precios IB (`fx-backfill`): los 9 pares del G10, 2.594 días cada uno, del 2016-12-05 al 2026-12-04.
  - FRED (`macro-update`): las 20 series. Tipos al día (EUR y GBP hasta 2026-01). IPC al día en USD, EUR, CHF,
    NOK y SEK; congelado en GBP y CAD (2025-03), AUD y NZD (2025-01) y JPY (2021-06).
- Por la regla de antigüedad de `config.py`, la estrategia de valor solo usa USD, EUR, CHF, NOK y SEK en los
  periodos recientes (JPY desde finales de 2021). Detalle en `docs/investigacion.md`.

- **Laboratorio G10 (2026-12-04): ninguna estrategia supera el listón de la suerte.** Catálogo versión 2 con 34
  estrategias (24 + 10 de velas): listón 0,73; la mejor, carry por pares, Sharpe 0,52 (27 %). Detalle en
  "Historial de sesiones".

### Pendientes (en orden)

1. Decidir con Javier el siguiente paso (ver "Próximos pasos"): no hay ninguna estrategia candidata.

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

## Decisiones

- 2026-12-03 · Universo: G10 sin CNH (se puede añadir con una línea en cada CSV).
- 2026-12-03 · Tipos: interbancario a 3 meses de la OCDE para todas las monedas (misma definición, comparables).
- 2026-12-03 · Datos mensuales con 2 meses de retraso y trimestrales con 4, para no usar datos no publicados.
- 2026-12-04 · Una serie que deja de actualizarse se descarta: inflación tras 6 meses sin dato nuevo, tipos tras 12.
- 2026-12-03 · Misma metodología que el Ibex: parámetros estándar, 2018-2021 para elegir, 2022-2026 para validar,
  Sharpe deflactado.

## Próximos pasos

Hecho el 2026-12-04: datos del G10, laboratorio, prueba de la libra y velas (nada supera el listón). Opciones:

1. Carry como único candidato razonable: rentabilidad baja sin apalancamiento y sin significación estadística.
   Para darle valor haría falta más historia (FRED tiene tipos desde los años 90; IB solo da 10 años de precios).
2. Combinar carry de divisas con la estrategia B del Ibex como diversificación (comprobar la correlación).
3. Aparcar forex y seguir con el Ibex.
4. Comprobar en el Ibex (mercado distinto, prueba independiente) si las velas funcionan al revés que su lectura
   clásica, como sugieren Qstick y momentum de cuerpos en divisas. Reglas fijadas antes de mirar.
5. Leer los libros aún no usados (*Algorithmic Trading Methods*, *Quantitative Finance*,
   *Quantitative Trading Strategies*) en busca de estrategias concretas.

## Pendientes y avisos

- El carry de IB real (swaps) puede diferir del diferencial de tipos interbancarios; el coste por par es una
  estimación (`fx_pairs.csv`).
- En divisas suele usarse apalancamiento: las rentabilidades del laboratorio son sin apalancar (comparar por Sharpe).
- Fuera del `.venv` de Javier (sin `ib_async`), 2 tests de `core/tests/test_sources.py` fallan al importarlo; en
  su PC y en la CI pasan. `ruff format --check` marca `ibex/README.md` con versiones nuevas de ruff (sin arreglar).
