# Bitácora del proyecto ibex-research

Registro de hallazgos, decisiones y próximos pasos, para saber por dónde seguir en cada sesión.
Las entradas más recientes van arriba dentro de cada sección.

## Estado actual (2026-12-04, versión 0.5.0)

- Código en GitHub: https://github.com/javier2872/Calculator, rama `main`. Commit inicial `1bb8372` (2026-12-02)
  y commit del 2026-12-03 con series macro, oro, estrategia B y esta bitácora (ver `git log`).
  Desde el 2026-12-03 el proyecto está en la carpeta `ibex/` del repo (antes en la raíz). Bitácora general en
  `../CLAUDE.md`. En el PC de Javier: clonado en `C:\Projectos\Trading\Calculator` el 2026-12-04 (hecho); la base
  de datos está en `Calculator\ibex\data`. La carpeta antigua `ibex-research` ya no existe.
- `data/*.db` no se sube (está en `.gitignore`); la base de datos vive solo en el PC de Javier.
- Base de datos: 35 acciones, precios 2016-12 -> 2026-12, 4 cruces del euro y 10 series macro
  (BCE, Fed, Brent, WTI, gas EE. UU. diario, gas Europa mensual, oro desde 2020 vía MetalCharts).
- **Estructura (0.4.0):** paquetes `cli/` (data, quality, macro, strategies + `main.py` con la tabla de comandos),
  `sources/` (yahoo propia; IB, FRED, MetalCharts, CSV vienen de `trading_core`, carpeta `../core`), `storage/` (`schema.sql`, db, prices, fx, macro,
  issues; `storage.<función>` sigue funcionando gracias a `storage/__init__.py`) y `strategies/` (A: macd_rsi,
  signals, evaluation; B: momentum). Indicadores y métricas de backtest en `trading_core`. Mapa en `docs/arquitectura.md`.
- **Estrategia B implementada** (`strategies/momentum.py`, comandos `run-strategy-b`, `strategy-b-report`, `strategy-b-now`).
  Reproduce la investigación: 13,5 % anual, Sharpe 0,98, caída máx. −16,7 %, Covid −9,4 % (2018-2026).
- **Paper trading de la estrategia B en marcha (2026-12-04):** Javier la prueba en la cuenta paper de IB. Comando
  nuevo `strategy-b-orders --capital 5000 [--holdings cartera.csv]` (`strategies/orders.py`): acciones enteras a
  comprar o vender, con el último cierre sin ajustar; las órdenes las introduce Javier en TWS. Con la decisión del
  2026-11-30 y 5.000 €: 10 valores (ACX, ELE, ENG, IBE, IDR, LOG, MTS, PUIG, REP, UNI), unos 300-357 € cada uno,
  68 % invertido (71 % objetivo; el resto se pierde al redondear a acciones enteras).
- La estrategia A sigue en el código, pero descartada como estrategia principal.
- Libros de referencia extraídos en `C:\Projectos\libros\trading\extraido` (Kaufman, Liu, Hilpisch, Kissell,
  Quantitative Finance).

## Cómo retomar el trabajo

1. Leer esta bitácora entera (sobre todo "Estado actual", "Decisiones" y "Próximos pasos").
2. Pedir acceso a `C:\Projectos\Trading\ibex-research` (y a `C:\Projectos\libros\trading\extraido` si hacen falta
   los libros). Trabajar sobre una COPIA de `data/market_data.db` para cualquier análisis.
3. Desde la nube no hay acceso a IB, FRED, Yahoo ni MetalCharts: las descargas las ejecuta Javier en su PC
   (`ibex-data update`, `macro-update`...). Para trabajar (desde la raíz del repo): `pip install -e core -e "ibex[ib,dev]"` (sin `ib_async` fallan 2
   tests de `test_sources.py`). Antes de cada commit: `ruff check src tests`, `ruff format src tests`, `mypy`,
   `pytest` (lo mismo ejecuta la CI de GitHub en cada push).
   Para refactorizar sin cambiar resultados: guardar antes la salida de los comandos (status, quality, A y B) sobre
   una copia de la base de datos y compararla después (así se hizo en la 0.3.0).
4. Comandos de la estrategia B: `ibex-data run-strategy-b`, `strategy-b-report`, `strategy-b-now`,
   `strategy-b-orders`. Rutina mensual de paper: tras el cierre del último día del mes, `update`, `build-best`,
   `run-strategy-b` y `strategy-b-orders --capital <valor de la cuenta> --holdings <cartera.csv>`; operar al cierre
   del día siguiente y anotar precios reales y comisiones.
5. Norma de trabajo: antes de cambiar cualquier archivo del proyecto, explicar a Javier qué se cambia y esperar su ok.

### Metodología usada en las comparaciones (para poder repetirlas)

- Precios: `prices_best.adj_close`, con arrastre del último cierre en días sin dato. Universo: los 35 actuales.
- Ejecución: decisión al cierre de t, se opera al cierre de t+1, la posición cuenta desde la rentabilidad de t+2.
- Costes: 0,1 % por lado sobre la rotación. Estrategias por valor: una porción 1/N por acción (liquidez si no está
  dentro). Rankings: 10 valores a partes iguales, rebalanceo a fin de mes.
- Elección con 2018-2021 y validación con 2022-2026. Sharpe deflactado de Bailey y López de Prado (2014), con
  N = número total de estrategias probadas, para separar ventaja real de suerte.
- Scripts de investigación en `research/` (necesitan numpy; ver `research/README.md`). Resumen de resultados en
  `docs/investigacion.md`.

## Historial de sesiones

- 2026-11-30/12-01 · Capa de datos: IB, Yahoo, FRED, CSV; `prices_best`; controles de calidad; estrategia A.
- 2026-12-02 · Primer commit en GitHub (`1bb8372`). Estrategia A evaluada: no aporta valor. Probado y descartado un
  stop del 8 %. Análisis de riesgo de A, divisas, Ichimoku, Bollinger, Supertrend. Añadidas a `macro_series.csv`
  Brent, WTI, gas Henry Hub y gas Europa (FRED) y el oro (nuevo proveedor `metalcharts` en `sources.py`/`cli.py`;
  MetalCharts solo devuelve el oro desde 2020: los años anteriores dan 404).
- 2026-12-04 · Costes reales de operar la estrategia B (tarifas publicadas a diciembre de 2026; revisarlas antes de
  operar). Interactive Brokers en BME: 0,05 % del importe con mínimo de 3 € por orden (SmartRouting); sin custodia
  ni inactividad. DEGIRO en BME: 2 € fijos por orden (1 € de comisión + 1 € de tramitación, canon de bolsa
  incluido); sin custodia ni inactividad. Tasa Tobin: 0,2 % en las compras de empresas españolas con más de 1.000
  millones de capitalización, con cualquier bróker. La estrategia B cambia de media 4,1 valores al mes (18 de 107
  meses sin cambios). Con 5.000 € (órdenes de ~350 €): 0,86 % por orden en IB y 0,57 % en DEGIRO, frente al 0,1 %
  del backtest; operando solo los cambios de valor, ~14 €/mes en IB (~3,3 % anual) y ~10 €/mes en DEGIRO (~2,3 %);
  reajustando además los pesos cada mes, 30-40 €/mes.
- 2026-12-04 · Comprobaciones con datos (copias de la base): 5.000 € en la estrategia B desde 2018 → 15.774 €
  (+1,14 % al mes de media, mediana +0,85 %; 68 de 108 meses en positivo; peor mes −12,3 %, mejor +9,8 %;
  2025 +62,8 % pesa mucho). Ponerse en corto cuando el filtro manda liquidez EMPEORA la estrategia: corto en los
  10 peores 11.308 € (caída −27,5 %), corto en todo el Ibex 11.657 € (−24,7 %); solo ayuda en el Covid. En
  crisis cortas (oct-2018, Ómicron, mar-2023) B pierde más que el índice (−10/−12 %) porque el filtro es
  mensual; en el Covid protegió (−9,4 % frente a −39,6 %). Javier decide poner B a prueba en paper.
- 2026-12-03 · Volumen frente a materias primas y divisas. Laboratorio de 25 estrategias + 15 de los libros
  (Kaufman, Elder, Liu, Hilpisch). Implementada la estrategia B (3 comandos, 2 tablas, 8 tests). Subido a GitHub
  (`4a11470`). Después, refactor 0.3.0: paquetes cli/sources/storage/strategies, ruff + mypy + pre-commit + CI,
  docs/ y research/. Comprobado que 19 comandos y 20 tablas dan resultados idénticos. Versión 0.4.0: proyecto en
  `ibex/` y código común en `trading_core` (`core/`); de nuevo salidas idénticas. Sin cambios de seguridad
  (bloque propuesto y no aprobado: IB en solo lectura, descargas restringidas, validación de entradas).

## Resultados

### 2026-12-03 · Comparación de 40 estrategias (2018-2021 para elegir, 2022-2026 para validar)

Scripts de investigación fuera del proyecto; costes 0,1 % por lado; ejecución al cierre siguiente; Sharpe
deflactado (López de Prado) para corregir por número de pruebas (umbral por suerte con 40 pruebas: 0,78).
- Comprar y mantener: 14,6 % anual, Sharpe 0,85, caída −39,9 %.
- Momentum 12-1 (10 mejores): 22,8 %, 1,15, −35,9 % (prob. real 85 %). Único que se mantiene en ambos periodos.
- Momentum + filtro Ibex > media 200: 17,9 %, 1,08, −20,8 %. Con control de volatilidad 15 %: 13,5 %, 0,98, −16,7 %.
- Ninguna supera el 95 % de probabilidad real: 9 años de datos no bastan para demostrar ventaja.
- Sin valor: reversión a la media (RSI(2), Bollinger, IBS, estocástico), osciladores de volumen (OBV, Chaikin, MFI),
  picos de volumen, pairs trading por cointegración, momentum largo-corto, KAMA, Elder, Ichimoku, Supertrend.
- Efecto fin de mes: el mejor en 2018-2021 (Sharpe 1,47) y el peor en 2022-2026 (−0,25): ejemplo de sobreajuste.
- Divisas y materias primas: relaciones simultáneas (Repsol-Brent 0,42; bancos-EUR/JPY ~0,35; eléctricas contra
  gas europeo ~−0,2) pero NO anticipan el mes siguiente; añadirlas a un modelo lo empeora. Filtro EUR/USD:
  1.º en 2018-2021 y 16.º en 2022-2026 (suerte). El volumen sí sube los días de grandes movimientos (Repsol +23 %
  con el Brent, bancos +21 % con el EUR/USD), pero no indica la dirección.
- Modelo walk-forward (ridge) con MACD, RSI, divisas y materias: acierto al ordenar ≈ 0 (azar).

### 2026-12-02 · Estrategia A "tendencia confirmada" (macd_rsi_tendencia v1.0) — PROVISIONAL

Ejecutada sobre una copia de la base de datos (`run-strategy`, `evaluate-signals`, `signals-report`).
Parámetros fijos de `STRATEGY_A`, costes 0,10 % por lado, entrada/salida en la apertura siguiente.

- 6.526 señales (3.176 compras, 3.350 ventas) -> 3.169 operaciones (6 abiertas), 2017-01-25 -> 2026-12-01.
- Acierto 39,1 % · media neta +0,77 % · mediana neta -1,10 % · duración media 13 sesiones.
- Tiempo en mercado ~50 % en todos los valores.
- Media por valor: estrategia +83,1 % frente a comprar y mantener +251,3 %.
  Supera a comprar y mantener solo en 5 de 35: ACX, GRF, IAG, SCYR, TEF.
- Rentabilidad bruta media tras la señal:
  - compra: +0,3 % (5 ses), +1,2 % (20 ses), +3,4 % (60 ses)
  - venta:  +0,0 % (5 ses), +0,9 % (20 ses), +3,4 % (60 ses)

Conclusión: la venta no anticipa caídas (tras una venta el precio sube lo mismo que tras una compra);
el cruce del MACD por sí solo apenas distingue momentos buenos de malos. Sin indicios de ventaja por ahora.
Sesgo de supervivencia sin corregir (solo los 35 valores actuales del índice).

## Decisiones

- 2026-12-04 · Bróker: paper trading en Interactive Brokers (integrado con el proyecto y con cuenta demo). Con
  dinero real y poco capital (5.000-10.000 €), DEGIRO es más barato para ejecutar las órdenes (sin API ni demo:
  órdenes a mano con `strategy-b-orders`); con 20.000-25.000 € o más la diferencia pesa poco. En la práctica, solo
  se operan los cambios de valor; los pesos no se reajustan cada mes salvo desviaciones grandes.
- 2026-12-04 · La estrategia B sigue solo en largo: en caídas, liquidez y no cortos (los cortos empeoran el
  resultado, ver historial). Paper trading con revisión mensual; el control de volatilidad se ajusta solo a fin de
  mes en la práctica (en el backtest cambia cada día: diferencia a medir).
- 2026-12-03 · Estrategia principal: B = momentum 12-1 (10 valores) + filtro Ibex a partes iguales > media 200
  + control de volatilidad 15 % (60 sesiones). Parámetros fijos (versión 1.0).
- 2026-12-02 · Descartado el stop de pérdidas del 8 % en la estrategia A (baja la rentabilidad de 6,9 % a 5,9 %).
- 2026-12-02 · Divisas y materias primas se guardan como contexto, no deciden compras ni ventas.
- 2026-12-02 · Las reglas de cada estrategia se fijan ANTES de mirar resultados; no se ajustan parámetros
  mirando el backtest. Una variante nueva es una estrategia/versión nueva, no un retoque de la anterior.
- Prueba en cuenta demo/paper de Interactive Brokers antes de operar en real.
- Foco: acciones del Ibex 35 con el contexto del euro y sus cruces (EUR/USD, GBP, JPY, CNH) y tipos de interés.
- Python, SQLite, sin pandas en el núcleo.

## Próximos pasos

1. Importar la composición histórica del Ibex 35 (empresas que salieron): el sesgo de supervivencia es lo que más
   puede estar inflando el momentum.
2. Ampliar la historia (si IB lo permite, desde 2005-2010) para incluir 2008 y 2011-2012.
3. Paper trading de la estrategia B con IB (EN MARCHA desde 2026-12-04): cada fin de mes `strategy-b-orders`;
   mantener 6-12 meses y comparar con el backtest (precios, comisiones reales frente al 0,1 %, efecto de ajustar
   la volatilidad solo una vez al mes). Verificar de paso los símbolos y la bolsa (BM) en IB.
4. Recalcular la estrategia B con costes reales de IB y DEGIRO (mínimo por orden + Tasa Tobin del 0,2 % en
   compras) para 5.000, 10.000 y 25.000 €, y con la regla de operar solo los cambios de valor.
5. Opcional: optimización walk-forward de parámetros, y versión 1.1 con ajuste de volatilidad semanal o mensual.

## Pendientes y avisos

- Propuesta de seguridad pendiente (no aprobada aún): conectar IB con `readonly=True`, descargas solo HTTPS a
  dominios permitidos con límite de tamaño y reintentos, validación de entradas de la CLI, escrituras en transacciones.
- Sin verificar en real: código de bolsa de IB (`IB_PRIMARY_EXCHANGE = "BM"`), símbolos de IB, si el volumen
  es solo BME o consolidado, permisos de EUR/CNH, ids de FRED.
- El oro solo tiene datos desde 2020 (MetalCharts); el gas europeo es mensual (FRED) y se usa con 1 mes de retraso.
- Los resultados de todas las estrategias están afectados por el sesgo de supervivencia (solo 35 valores actuales).
- El backtest subestima los costes con poco capital: usa 0,1 % por lado, sin mínimo por orden ni Tasa Tobin.
- Antes de cambiar cualquier archivo del proyecto: explicar a Javier qué se va a cambiar y esperar su aprobación.
