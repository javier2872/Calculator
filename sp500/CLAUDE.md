# Bitácora del proyecto sp500-research

Registro de hallazgos, decisiones y próximos pasos. Normas comunes en `../CLAUDE.md`.

## Estado actual (2026-12-08, versión 0.3.0)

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

- **Fase 3 hecha (2026-12-07):** laboratorio en `research/laboratorio.py` (20 estrategias + 2 referencias, reglas
  fijadas a las 20:40 UTC antes de ejecutar). **Ninguna supera de forma convincente a comprar y mantener SPY**
  (Sharpe 0,76, 13,5 % anual en USD, 14,8 % en EUR, caída máxima −34 %). Ver "Resultados del laboratorio".

- **Estrategia M (momentum 6-1) v1.0 en paper trading desde el 2026-12-08** (decisión de Javier). Reglas en
  `src/sp500_data/strategies/momentum.py` y `config.STRATEGY_M`, idénticas a las del laboratorio (mismos valores
  elegidos en los 120 fines de mes). Comandos `momentum-now` y `momentum-orders`. Primera cartera (decisión del
  2026-11-30): MRNA, CRL, MPC, RVTY, VEEV, VLO, PSX, ZBRA, IQV y MTD.

### Pendientes (en orden)

1. **Javier, cada fin de mes:** `prices-update` tras el cierre del último día, `momentum-orders` y órdenes en TWS
   (paper) al día siguiente. Llevar la cartera en un CSV `ticker,shares` para `--holdings`. De vez en cuando,
   `load-universe`. Activar el permiso de fracciones en la cuenta paper (con 5.000 € y acciones enteras solo se
   invierte ~68 %: MTD cuesta ~1.700 USD).
2. Revisión a los 12 meses (diciembre de 2027) frente a SPY: sobre todo, que la ejecución se parezca al backtest
   (12 meses no bastan para confirmar nada con estadística; en el backtest hubo caídas de hasta −40 %).
3. El mensaje de error de símbolo desconocido de `core` (`ibkr.py`) nombra `ibex-data find-symbol`: hacerlo
   genérico.

## Cómo retomar el trabajo

1. Leer esta bitácora y la del Ibex (`../ibex/CLAUDE.md`, metodología y estrategia B).
2. Trabajar sobre una COPIA de `data/sp500_data.db`.
3. Desde la nube no hay acceso a IB: las descargas las ejecuta Javier.

## Historial de sesiones

- 2026-12-07 · Proyecto creado (versión 0.1.0, `trading_core` 0.3.0). `core` añade a `IBKRSource` la moneda
  (USD) y la descarga solo ajustada (una petición por valor: ~2,5 horas en lugar de ~25 con la serie sin ajustar
  año a año). Tests: sp500 8 (cobertura 91 %), core 26, ibex 78 y forex 64, todos en verde.
- 2026-12-07 · Versión 0.2.0: laboratorio de estrategias (fase 3) en `research/laboratorio.py`, sobre copias de
  `sp500_data.db` y `fx_data.db`. Ninguna estrategia supera de forma convincente a SPY; la estrategia B no
  funciona en el S&P 500.
- 2026-12-08 · Versión 0.3.0: estrategia M (momentum 6-1) para paper trading, comandos `momentum-now` y
  `momentum-orders` (con fracciones). Tests: sp500 12 (cobertura 90 %).

## Resultados del laboratorio (2026-12-07, 5.000 €, con costes de IB, 2018-2026)

| Estrategia | Anual USD | Anual EUR | Sharpe | Caída máx. | Sharpe 18-21 | Sharpe 22-26 | P.real |
|---|---|---|---|---|---|---|---|
| SPY (comprar y mantener) | 13,5 % | 14,8 % | 0,76 | −34 % | 0,88 | 0,64 | — |
| S&P 500 a partes iguales | 11,9 % | 13,3 % | 0,67 | −40 % | 0,75 | 0,60 | — |
| Momentum 6-1 (10 mejores) | 18,8 % | 20,2 % | 0,67 | −40 % | 0,52 | 0,77 | 88 % |
| Momentum 12-1 (10 mejores) | 13,8 % | 15,2 % | 0,53 | −51 % | 0,32 | 0,67 | 78 % |
| Baja volatilidad (10) | 7,3 % | 8,5 % | 0,51 | −32 % | 0,66 | 0,35 | 75 % |
| Estrategia B (la del Ibex) | 1,0 % | 2,2 % | 0,14 | −41 % | −0,22 | 0,46 | 35 % |

- La elegida con las reglas (mejor en 2018-2021) era baja volatilidad: en 2022-2026 cae al puesto 7 de 20.
  Ninguna superó a SPY en 2018-2021. Correlación de puestos entre periodos +0,68 (el momentum funciona en los
  dos; la operativa técnica de corto plazo no).
- Estrategia B: el filtro de la media 200 la sacaba antes de las recuperaciones rápidas (finales de 2018, 2020) y
  el control de volatilidad la dejaba al 50 % invertida de media.
- Técnicas valor a valor (RSI, MACD, Supertrend, OBV, Bollinger, Donchian...): con 5.000 € entre ~500 valores
  cada posición son ~11 USD y cada orden cuesta el 1 %; sin costes tampoco mejoran a comprar y mantener.
- Momentum 6-1: 5.000 € → ~25.700 € (SPY ~17.100 €). El +82 % de 2026 viene de memoria y almacenamiento (SNDK,
  WDC, STX, MU), no de un dato raro.
- Euro: sumó ~1,3 puntos al año en este periodo (el dólar se revalorizó); en otro periodo puede restar.
- Umbral de suerte (Sharpe deflactado) con los Sharpe sin costes, como en forex: si no, las estrategias hundidas
  por los costes lo inflan (salía 1,97).
- Avisos: cobertura del 89 % (faltan sobre todo los que salieron, lo que favorece a las estrategias); dividendos
  brutos (la retención del 15 % restaría ~0,2 % al año); salto de MRNA (+177 % el 2026-08-19) sin confirmar, sin
  efecto en el momentum (no lo tenía ese día).

## Decisiones

- 2026-12-07 · Composición histórica del índice (opción recomendada, elegida por Javier) en lugar de solo las
  empresas actuales: un valor solo cuenta mientras estuvo en el índice. Fuente: fja05680/sp500 (licencia MIT).
- 2026-12-07 · Universo de descarga: los valores que estuvieron en el índice en algún momento desde 2016-01-01.
- 2026-12-07 · Javier decide dejar fuera los 5 valores actuales sin precios (AES, KVUE, PSKY, TECH, WBD; IB no
  los reconoce sin indicar la bolsa). Si se quieren añadir: `set-symbol --ticker X --ib-symbol "X@NYSE"` (o
  NASDAQ) y `prices-backfill --ticker X`.
- 2026-12-07 · Precios solo ajustados (ADJUSTED_LAST de IB): es lo que usan las estrategias; el último cierre
  ajustado coincide con el real. Sin precios sin ajustar ni datos de calidad de una segunda fuente por ahora.
- 2026-12-07 · Datos del laboratorio: se excluye PARA (IB devolvió precios de otro contrato: de 113 millones a
  2 USD) y se anulan tres saltos falsos de un día por splits mal ajustados (CMCSA 2017-02-17 y 2017-02-21, RJF
  2021-09-22). Los demás saltos grandes son reales (APA y OXY en marzo de 2020, PCG en 2019, GL en 2024).
- 2026-12-08 · Javier elige seguir en paper trading el momentum 6-1 (estrategia M v1.0) en el S&P 500 y la
  estrategia B en el Ibex. Aviso dejado por escrito: el momentum 6-1 no fue la elegida con las reglas (en
  2018-2021 lo fue baja volatilidad) y no pasa el Sharpe deflactado (88 %, hace falta 95 %); es una prueba sin
  dinero real. Fracciones de acción con 4 decimales; capital en USD (5.000 € ≈ 5.400 USD).
- Metodología (la del Ibex): reglas antes de mirar, 2018-2021 para elegir y 2022-2026 para validar, Sharpe
  deflactado con todas las pruebas, costes reales de IB para acciones de EE. UU., y efecto del EUR/USD aparte.

## Próximos pasos

1. Seguir la estrategia M en paper trading (ver pendientes).
2. Pruebas de volumen (acumulación y distribución, entradas y salidas del índice, flujos de fin de mes),
   propuestas el 2026-12-07: aparcadas por decisión de Javier.

## Pendientes y avisos

- Supervivencia, aún parcial: IB no suele tener el histórico de los valores que ya no cotizan. Cobertura medida
  con `status`: 89,0 % de los días-valor dentro del índice (2026-12-07). Los que salieron por quiebra o hundimiento son los que más
  faltan, así que los resultados pueden seguir algo inflados.
- Tickers reutilizados por otra empresa: se marcan como sospechosos y no deben usarse fuera de su periodo.
- Cambios de ticker (p. ej. FB → META) aparecen como dos valores; IB solo reconoce el actual, así que el periodo
  con el ticker antiguo puede quedar sin precio.
