# forex-research (`forex-data`)

Divisas del G10: precios diarios, tipos de interés e inflación, y un laboratorio de estrategias con la misma
metodología que el proyecto del Ibex (parámetros estándar, elección antes de 2022 y validación después, Sharpe
deflactado, costes y carry incluidos). Usa el paquete común `trading_core` (`../core`).

> Investigación con datos históricos, no una recomendación de inversión.

## Monedas y pares

EUR, USD, GBP, JPY, CHF, AUD, NZD, CAD, NOK y SEK; pares frente al dólar: EURUSD, GBPUSD, AUDUSD, NZDUSD, USDJPY,
USDCHF, USDCAD, USDNOK, USDSEK (`data/reference/fx_pairs.csv`, con el coste estimado por lado de cada par). Cualquier
otro cruce (EURJPY, GBPCHF...) se calcula a partir de ellos. Para añadir una moneda (p. ej. CNH): una línea en
`currencies.csv` y otra en `fx_pairs.csv`.

Tipos de interés: interbancario a 3 meses de la OCDE en FRED (`IR3TIB01xxM156N`). Inflación (solo para la
estrategia de valor): IPC de EE. UU., IPC armonizado de Eurostat (EUR, CHF, NOK, SEK) y series de la OCDE (GBP, JPY,
CAD, AUD, NZD), todas en FRED (`data/reference/currencies.csv`). Las series mensuales se usan con dos meses de
retraso, para no utilizar datos que aún no se habían publicado, y una serie que deja de actualizarse se descarta
(inflación tras 6 meses sin dato nuevo, tipos tras 12).

## Cómo arrancar

Desde la raíz del repositorio Calculator:

```powershell
pip install -e core -e "forex[ib,dev]"
cd forex
forex-data init-db
forex-data load-reference      # 10 monedas (con sus series de FRED) y 9 pares
forex-data macro-update        # tipos e inflación desde FRED
forex-data fx-backfill --pair EURUSD   # prueba con un par (IB Gateway paper abierto, puerto 4002)
forex-data fx-backfill         # los 9 pares (lento por los límites de IB)
forex-data fx-backfill-hourly --pair EURUSD   # velas de 1 hora con spread: prueba con un par
forex-data fx-backfill-hourly  # los 9 pares, 5 años: varias horas por los límites de IB (puede quedarse corriendo)
forex-data fx-update-hourly    # horas nuevas desde la última descarga
forex-data lab-hourly          # 31 estrategias por horas con costes reales de IB (3 escenarios, ~1-2 minutos)
forex-data status
forex-data lab                 # todas las estrategias
forex-data positions --strategy "Carry + momentum"
```

Sin IB: `forex-data import-fx-csv --pair EURUSD --file eurusd.csv` (columnas `date,open,high,low,close`).
Ejecuta los comandos desde la carpeta `forex` (las rutas `data/...` son relativas).

## Estructura

```
forex/
├── data/reference/   currencies.csv (monedas, series de tipos e inflación) · fx_pairs.csv (pares y costes)
├── src/forex_data/
│   ├── cli/          data (descargas, importaciones, status) · research (lab, positions)
│   ├── storage/      schema.sql y funciones
│   ├── market.py     valor de cada moneda, cruces, tipos e inflación por día
│   └── strategies/   engine (simulación con costes y carry) · catalog (24 estrategias) · lab (evaluación)
├── tests/  docs/  research/
```

## Estrategias del catálogo

- Tendencia por par: media 200, cruces 50/200 y 42/252, Donchian 55/20, MACD, Supertrend, KAMA, Ichimoku, momentum
  absoluto a 12, 3 y 1 meses.
- Reversión y osciladores por par: RSI 14, RSI(2) de Connors, Bollinger, estocástico, Hilpisch (media 25), contrario
  semanal.
- Entre monedas (mensual, larga un tercio y corta otro): momentum 12-1 y 3 meses, reversión 1 mes, carry, carry +
  momentum, carry con control de volatilidad al 10 %, valor (paridad del poder adquisitivo a 5 años).
