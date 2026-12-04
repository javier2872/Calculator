# ibex-data

Almacén de datos de mercado para investigar el **Ibex 35** con contexto del **euro y sus cruces** (EUR/USD, EUR/GBP, EUR/JPY, EUR/CNH) y **tipos de interés** de los bancos centrales.

Esto es solo la **capa de datos** (el primer bloque del sistema). Todavía no hay estrategia, ni señales, ni órdenes. Sirve para tener datos limpios, guardados y comprobados sobre los que construir lo siguiente.

> Es información y herramientas de trabajo, no una recomendación de inversión.

## Para qué sirve cada cosa

```
ibex/   (dentro del repositorio Calculator)
├── pyproject.toml              Proyecto, dependencias, comando `ibex-data` y configuración de ruff, mypy y pytest
├── README.md · CHANGELOG.md    Este documento · historial de versiones
├── CLAUDE.md                   Bitácora: estado, decisiones, resultados y próximos pasos
├── .github/workflows/ci.yml    Tests, estilo y tipos automáticos en cada push (Windows y Linux)
├── .pre-commit-config.yaml     Las mismas comprobaciones antes de cada commit
├── data/
│   ├── market_data.db          La base de datos (se crea sola; no se sube a git)
│   └── reference/              Listas de partida que TÚ puedes editar (acciones, cruces, series macro, revisiones)
├── docs/                       Arquitectura y metodología de la investigación
├── research/                   Scripts con los que se compararon las estrategias (no forman parte del paquete)
├── src/ibex_data/
│   ├── cli/                    Comandos de terminal, uno por tema: data, quality, macro, strategies
│   ├── sources/                De dónde vienen los datos (IB, FRED, MetalCharts y CSV desde trading_core; Yahoo propia)
│   ├── storage/                Base de datos SQLite: schema.sql y funciones por tema (precios, fx, macro, incidencias)
│   ├── strategies/             Estrategia A (macd_rsi, signals, evaluation) y estrategia B (momentum)
│   ├── consolidate.py          Serie única `prices_best` a partir de IB y Yahoo
│   ├── quality.py              Detecta datos sospechosos (saltos, huecos, volumen 0...)
│   └── config.py               Ajustes: rutas, puerto de IB, umbrales, parámetros de las estrategias
└── tests/                      Pruebas automáticas
```

Flujo: `sources/` obtiene los datos → `storage/` los guarda en `data/market_data.db` → `quality.py` los revisa y
`consolidate.py` crea `prices_best` → `strategies/` calcula señales y carteras sobre esa serie.

## Qué guarda la base de datos

| Tabla | Contenido |
|---|---|
| `instruments`, `index_membership` | Las acciones y cuándo formaron parte del índice |
| `prices_daily` | OHLC sin ajustar, cierre ajustado, volumen, fuente |
| `fx_pairs`, `fx_daily` | Cruces del euro, OHLC diario (sin volumen) |
| `macro_series`, `macro_observations` | Tipos oficiales (BCE, Fed y los que importes) |
| `cb_meetings` | Fechas de reuniones de bancos centrales |
| `fetch_log`, `fx_fetch_log` | Registro de cada descarga: qué, cuándo, si falló |
| `quality_issues`, `fx_quality_issues` | Datos sospechosos detectados |

## Cómo arrancar (paso a paso)

Requisitos: Python 3.10 o superior.

```bash
cd Calculator/ibex                     # carpeta del proyecto dentro del repositorio
python -m venv .venv                      # entorno aislado (una sola vez)
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -e ../core -e ".[ib,calendar,dev]"   # paquete común (core/) y el proyecto con sus extras

pytest                                    # opcional: comprueba que todo funciona
```

Prepara la base de datos y las listas (no necesita Interactive Brokers):

```bash
ibex-data init-db          # crea data/market_data.db
ibex-data load-universe    # las 35 acciones
ibex-data load-fx          # los 4 cruces
ibex-data load-macro       # las series de tipos
ibex-data status           # resumen: verás 35 acciones, 4 pares, 5 series y 0 precios
```

Ejecuta siempre los comandos **desde la carpeta `ibex`**: las rutas `data/...` son relativas.

### Descargar datos de mercado (necesita Interactive Brokers)

1. Abre **IB Gateway** (o TWS) con tu cuenta **paper** y activa la API (puerto 4002 en Gateway paper; se cambia en `config.py`).
2. Prueba con un solo valor:
   ```bash
   ibex-data backfill --ticker SAN
   ibex-data fx-backfill --pair EURUSD
   ```
3. Si va bien, la descarga completa (lenta, ~2 horas, por los límites de IB): `ibex-data backfill` y `ibex-data fx-backfill`.
4. Para mantenerlo al día: `ibex-data update` y `ibex-data fx-update`.
5. Revisa la calidad: `ibex-data quality` y `ibex-data fx-quality`.

### Tipos de interés y calendario (no necesita IB)

```bash
ibex-data macro-update                                          # BCE, Fed, petróleo y gas desde FRED; oro desde MetalCharts
ibex-data import-macro-csv --code BOE_BANK_RATE --file boe.csv  # columnas: date,value
ibex-data import-meetings --file reuniones.csv                  # columnas: bank,meeting_date
ibex-data next-meetings
```

### Si no tienes IB: importar un CSV

```bash
ibex-data import-csv --ticker SAN --file san.csv --source mi_fuente
```
Columnas: `date,open,high,low,close,adj_close,volume`.

## Cómo ver los datos

La base es un archivo SQLite estándar. Puedes abrirla con **DB Browser for SQLite** (gratis) o desde Python:

```python
import sqlite3
con = sqlite3.connect("data/market_data.db")
for fila in con.execute("SELECT date, close, adj_close, volume FROM prices_daily "
                        "JOIN instruments i ON i.id = instrument_id WHERE ticker='SAN' "
                        "ORDER BY date DESC LIMIT 5"):
    print(fila)
```

## Revisar las incidencias de calidad

`ibex-data quality` ejecuta los controles y muestra solo las incidencias **abiertas**. Cada una se revisa y se marca con un estado:

| Estado | Significado |
|---|---|
| `real_event` | Movimiento real del mercado (no es un error) |
| `data_defect` | Defecto de la fuente de datos (falta una sesión, ajuste erróneo...) |
| `ignored` | Sin importancia |

```powershell
ibex-data review-issue --ticker GRF --date 2024-01-09 --status real_event --note "Caída real"
ibex-data import-reviews        # aplica data/reference/quality_reviews.csv (revisiones ya hechas)
ibex-data quality --all         # todas, con su estado
```

Tipos de incidencia: `big_jump` (se mueven a la vez el cierre sin ajustar y el ajustado), `adjustment_artifact` (salta solo el ajustado: defecto del factor de ajuste de la fuente), `missing_session`, `zero_volume`, `ohlc_*`, `source_mismatch`. Las incidencias abiertas que dejan de detectarse se retiran solas; las revisadas se conservan.

## Segunda fuente: Yahoo Finance (solo para contrastar)

Servicio no oficial, sin librerías extra: puede cambiar o limitar el acceso sin aviso. No sustituye a IB.

```powershell
ibex-data yahoo-backfill --ticker SAN     # prueba con un valor primero (símbolo SAN.MC)
ibex-data yahoo-backfill                  # los 35 valores
ibex-data compare-sources --ticker SAN    # IB frente a Yahoo: diferencia de cierre y cociente de volumen por año
ibex-data quality                         # ahora también compara los cierres entre las dos fuentes
```

- El símbolo de Yahoo es el ticker + `.MC` (`YAHOO_SUFFIX` en `config.py`). Si alguno difiere, se añade en `YAHOO_SYMBOL_OVERRIDES`.
- Los datos se guardan con `source = 'yahoo'`, junto a los de IB, nunca encima.
- El cierre de Yahoo (`close`) solo está ajustado por splits; el `adjclose` lo está además por dividendos.
- Tras la descarga, `quality` mostrará incidencias nuevas de la fuente `yahoo` (los mismos saltos reales); `ibex-data import-reviews` las marca con las revisiones ya hechas.

## Serie consolidada (`prices_best`)

`prices_daily` guarda cada fuente por separado. Para analizar y hacer backtest se usa `prices_best`, una sola serie por valor:

```powershell
ibex-data build-best                # todos los valores (se puede repetir: reconstruye la tabla)
ibex-data build-best --ticker IAG
```

Reglas (todas visibles en la columna `note` de cada fila):
1. **IB manda.** Si IB tiene la fecha, se usa su fila entera.
2. **Yahoo rellena huecos**, pero no con filas de volumen 0 (son días sin negociación, donde Yahoo repite el cierre anterior).
3. **Ajustes defectuosos conocidos** (`ADJ_CLOSE_OVERRIDES` en `config.py`): para IAG, antes del 2-jul-2020, el cierre ajustado sale de Yahoo. Si Yahoo no tiene esa fecha, se reescala el de IB con el cociente de la fecha más cercana, para que la serie no salte.

`price_source` y `adj_source` indican de qué fuente viene cada dato. Los cierres sin ajustar son siempre los de la fuente indicada en `price_source`.

## Estrategia A: "tendencia confirmada" (MACD + RSI)

Reglas, con parámetros FIJOS (`STRATEGY_A` en `config.py`; no se ajustan mirando resultados):
- **Compra:** el MACD (12, 26, 9) cruza al alza su línea de señal (histograma de ≤ 0 a > 0) y el RSI (14, Wilder) es < 70.
- **Venta:** el MACD cruza a la baja su línea de señal.
- **Resto:** mantener. Un RSI > 70 o < 30 se guarda como información (`rsi_flag`), no como señal.

```powershell
ibex-data build-best                 # antes: serie consolidada
ibex-data benchmark-backfill         # opcional: ^IBEX desde Yahoo, como referencia
ibex-data run-strategy               # indicadores (indicators_daily) y señales (signals); --ticker, --from
ibex-data evaluate-signals           # resultados a 5/20/60 sesiones y operaciones simuladas (trades)
ibex-data signals-report             # informe
```

Convenciones: las señales usan solo datos hasta ese día; se entra y se sale en la **apertura de la sesión siguiente**; todo en escala de precios ajustados (apertura ajustada = open × adj_close / close); solo largos, una posición por valor; costes de 0,1 % por lado. Cada señal guarda en `features` (JSON) los indicadores y el contexto: EUR/USD a 20 sesiones y diferencial BCE – Fed, que **no influyen** en la decisión.

**Cómo leer el informe.** Es **provisional**: falta la composición histórica del Ibex y las empresas que salieron del índice, así que está afectado por el sesgo de supervivencia. Los precios ajustados se calculan hoy con dividendos futuros respecto a cada fecha: es una aproximación razonable, pero no es exactamente lo que se habría visto en tiempo real. Comparar siempre con "comprar y mantener".

## Estrategia B: momentum + filtro del Ibex + control de volatilidad

Elegida tras comparar 40 estrategias (tendencia, osciladores, volumen, rankings, divisas, materias primas y las de los libros; ver `CLAUDE.md`). Parámetros FIJOS en `STRATEGY_B` (`config.py`):
- **Cada fin de mes**, al cierre del último día: momentum 12-1 de cada acción con un año de historia (subida entre hace 12 meses y hace 1 mes). Se compran las **10 mejores**, a partes iguales.
- **Filtro del Ibex:** si el Ibex a partes iguales está por debajo de su media de 200 sesiones, ese mes todo queda en liquidez.
- **Control de volatilidad**, cada día: se invierte mín(100 %, 15 % / volatilidad anual de las últimas 60 sesiones). Sin apalancamiento.
- Se opera al **cierre de la sesión siguiente** a la decisión; costes de 0,1 % por lado; precios ajustados.

```powershell
ibex-data build-best              # antes: serie consolidada
ibex-data run-strategy-b          # calcula y guarda (tablas portfolio_targets y portfolio_daily)
ibex-data strategy-b-report       # informe frente a comprar y mantener (--from 2018-01-01)
ibex-data strategy-b-now          # cartera que toca tener ahora y ranking provisional
ibex-data strategy-b-orders --capital 5000 --holdings cartera.csv   # acciones a comprar/vender
```

`strategy-b-orders` convierte la cartera objetivo en órdenes: `--capital` es el valor total de la cuenta (acciones +
liquidez) y `--holdings` un CSV con lo que ya tienes (`ticker,shares`; sin él, parte de cero). No envía nada a IB:
las órdenes se introducen a mano en TWS.

Resultado 2018-2026 (provisional): 13,5 % anual, Sharpe 0,98, caída máxima −16,7 % (comprar y mantener: 14,6 %, 0,85, −39,9 %). Afectado por el sesgo de supervivencia, que favorece especialmente al momentum. Probar primero en la cuenta paper de IB.

## Qué debes verificar antes de fiarte de los datos

1. **Código de la Bolsa de Madrid en IB**: `IB_PRIMARY_EXCHANGE = "BM"` en `config.py` no está comprobado.
2. **Símbolos de IB**: se usa el ticker como símbolo; algunos pueden diferir.
3. **ISIN**: la columna está vacía a propósito, no se adivinan.
4. **Volumen**: puede ser solo el de BME o el consolidado; queda como `unknown` hasta comprobarlo.
5. **Composición del índice**: solo están los 35 valores actuales. Falta importar la composición histórica (evita el sesgo de supervivencia).
6. **EUR/CNH**: puede requerir permisos en tu cuenta de IB.
7. **FRED** (BCE `ECBDFR`, Fed `DFF`): ids y acceso de red no probados desde el entorno de desarrollo.
8. **Calendario de bancos centrales**: copia las fechas de la web oficial de cada banco.
9. La conexión con IB y FRED no se ha probado en real; los tests usan datos simulados.

## Siguientes pasos previstos

Ingresos por divisa de cada empresa → estrategia v1 que solo registra señales → backtest → evaluador de riesgo → paper trading → automatización.

## Desarrollo

```powershell
pip install -e ../core -e ".[ib,dev]"   # paquete común + proyecto + herramientas de desarrollo
pre-commit install                # comprobaciones automáticas antes de cada commit (una sola vez)
pytest --cov                      # tests con cobertura
ruff check src tests              # estilo y errores típicos
ruff format src tests             # formato automático
mypy                              # tipos
```

GitHub Actions ejecuta lo mismo en cada push (`.github/workflows/ci.yml`). Normas: las reglas de una estrategia no se
ajustan mirando resultados (una variante es una versión nueva) y cada cambio se anota en `CHANGELOG.md` y `CLAUDE.md`.
