# Historial de cambios

## [0.7.0] - 2026-12-07

### Añadido
- Soportes y resistencias (`strategies/levels.py`), en diario (catálogo versión 4, 43 estrategias) y por horas
  (31 estrategias): pivotes del día anterior (rebote en S1/R1 y ruptura de R1/S1), niveles horizontales a partir
  de máximos y mínimos de giro tocados dos o más veces, retroceso de Fibonacci del 61,8 % y números redondos
  (cada 0,0050; 0,50 en los pares con yen). Reglas fijadas antes de ver resultados.

## [0.6.0] - 2026-12-07

### Añadido
- Laboratorio por horas, versión 2 (a petición de Javier): 22 estrategias más (26 en total), con las mismas reglas
  que el laboratorio diario aplicadas a velas de 1 hora: RSI 14, MACD 12/26/9, Ichimoku, estocástico; patrones de
  velas (envolvente, estrellas, martillo, Qstick, momentum de cuerpos); carry por pares, carry con entrada por
  velas y carry filtrado por RSI, MACD, Ichimoku o Bollinger; y combinaciones (RSI + MACD, MACD + Ichimoku,
  RSI + Ichimoku, velas confirmadas por MACD o por Ichimoku, carry + MACD + Ichimoku, y tendencia diaria con
  entrada RSI horaria). La salida muestra la familia de cada estrategia.

### Cambiado
- `lab-hourly`: el listón de la suerte se calcula con los Sharpe SIN costes de todas las pruebas, igual en los tres
  escenarios. Con costes, las reglas que operan miles de veces llegan a Sharpe −30 e inflaban la dispersión, de
  modo que la probabilidad real salía 0 % incluso para el carry.

## [0.5.0] - 2026-12-07

### Añadido
- Laboratorio por horas (`hourly.py`, comando `lab-hourly [--capital 5000]`): motor horario (decisión al cierre de
  la hora, se opera al cierre de la siguiente), costes de IB por orden (medio spread real de la hora + 0,2 pb con
  mínimo de 2 USD + 1,5 pb en lote impar < 25.000 USD), carry en el cambio de día de las 22:00 UTC y 4 estrategias
  intradía con reglas fijadas antes de tener los datos. Tres escenarios: capital en euros sin apalancar, 25.000 USD
  por par y sin costes (diagnóstico). Sharpe deflactado con todas las pruebas de forex (38 diarias + 4).

## [0.4.0] - 2026-12-07

### Añadido
- Datos horarios (fase 1 del laboratorio por horas): tabla `fx_hourly` (velas de 1 hora en UTC con spread medio
  de la hora) y comandos `fx-backfill-hourly [--years 5] [--pair]` y `fx-update-hourly`. Usa
  `trading_core` 0.2.0 (`fetch_hourly`). `status` muestra horas descargadas y spread medio por par.

## [0.3.0] - 2026-12-04

### Añadido
- `strategies/statarb.py`: pairs trading con cointegración (Liu, *Quantitative Trading Strategies*, cap. 8),
  con regresión y prueba de Engle-Granger sobre el último año (sin mirar al futuro), y previsión de volatilidad
  GARCH(1,1) (Kissell, *Algorithmic Trading Methods*) reestimada cada año con datos pasados.
- Catálogo versión 3: 4 estrategias de los libros (38 en total): pairs trading de AUD/NZD, NOK/SEK, EUR/CHF,
  CAD/NOK y AUD/CAD; momentum entre monedas de 6 meses; cruce de medias 3/20; carry con control de volatilidad
  GARCH.
- `research/velas_ibex.py` y sus reglas: prueba de la hipótesis de las velas al revés en el Ibex.

## [0.2.0] - 2026-12-04

### Añadido
- Patrones de velas japonesas con las reglas de Kaufman (`strategies/candles.py`): envolvente, estrella de la
  mañana y de la tarde, martillo / hombre colgado / estrella fugaz, Qstick de Chande y momentum de cuerpos.
- Catálogo versión 2: 10 estrategias nuevas (34 en total). 5 de velas solas y 5 de velas + carry por pares:
  referencia de carry por pares, entrada por velas a favor del carry, alarma de velas, y carry filtrado por
  Qstick y por momentum de cuerpos.
- `FxMarket` guarda también apertura, máximo y mínimo de cada par (`open`, `high`, `low`).

## [0.1.1] - 2026-12-04

### Cambiado
- Inflación: los códigos `CPALTT01...` de la OCDE ya no existen en FRED. Nuevas series: IPC de EE. UU.
  (`CPIAUCNS`), IPC armonizado de Eurostat para EUR, CHF, NOK y SEK (`CP0000xx...086NEST`) y series de la OCDE
  `xxxCPIALL...MEI` para GBP, JPY, CAD, AUD y NZD (congeladas en el primer trimestre de 2025).
- Un dato que no se renueva deja de usarse: inflación tras 6 meses sin dato nuevo y tipos de interés tras 12
  (`MAX_STALE_MONTHS_CPI` y `MAX_STALE_MONTHS_RATE` en `config.py`).

## [0.1.0] - 2026-12-03

### Añadido
- Proyecto forex-research dentro del repositorio Calculator, sobre el paquete común `trading_core`.
- Datos: 10 monedas del G10 y 9 pares frente al dólar (IB), tipos interbancarios a 3 meses e inflación (FRED),
  importación por CSV.
- Modelo de mercado con cruces y carry; motor de simulación con costes por par; catálogo de 24 estrategias y
  laboratorio (`forex-data lab`) con la metodología del proyecto del Ibex; `forex-data positions`.
- Scripts del primer análisis en `research/`, documentación y bitácora.
