# Arquitectura

## Flujo de datos

```
Interactive Brokers ─┐
Yahoo Finance ───────┤                         ┌─ quality.py ──── quality_issues
FRED ────────────────┼─ sources/ ─ storage/ ──┤
MetalCharts ─────────┤   (descarga)  (SQLite)  └─ consolidate.py ─ prices_best ─ strategies/ ─ signals, trades,
CSV ─────────────────┘                                                                        portfolio_*
```

1. **`sources/`** descarga y normaliza. IB (acciones y divisas), FRED (tipos, petróleo, gas), MetalCharts (oro) y
   CSV vienen del paquete compartido `trading_core.sources` (carpeta `core/` del repositorio); `yahoo` (contraste)
   es propia del Ibex. `ibex_data.sources` las reúne todas.
2. **`storage/`** guarda todo en `data/market_data.db`. El esquema está en `schema.sql`; las funciones se agrupan en
   `db` (conexión), `prices`, `fx`, `macro` e `issues`. `storage/__init__.py` las reúne, así que el resto del código
   usa `storage.<función>`.
3. **`quality.py`** detecta saltos, huecos, volumen cero y diferencias entre fuentes; las revisiones se guardan.
4. **`consolidate.py`** construye `prices_best`, una sola serie por valor (IB manda, Yahoo rellena huecos).
5. **`strategies/`** trabaja siempre sobre `prices_best`:
   - Estrategia A (descartada): `macd_rsi` (reglas), `signals` (indicadores y señales), `evaluation` (operaciones).
   - Estrategia B (principal): `momentum` (selección mensual, filtro del Ibex, control de volatilidad, backtest).
6. **`cli/`** expone todo como comandos `ibex-data …`. Cada archivo (`data`, `quality`, `macro`, `strategies`)
   registra sus comandos con `register(sub)` y devuelve sus funciones; `main.py` solo crea el parser y despacha.

## Código compartido

`trading_core` (carpeta `core/`) contiene lo que usan también otros proyectos del repositorio: `indicators`
(EMA, MACD, RSI, media móvil), `db` (conexión SQLite y utilidades), `sources` (IB, FRED, MetalCharts, CSV, HTTP)
y `backtest` (rentabilidad, Sharpe, caída máxima, Sharpe deflactado).

## Principios

- El núcleo solo usa la biblioteca estándar de Python (sin pandas ni numpy).
- Indicadores causales: el valor del día t solo usa datos hasta t.
- Ninguna decisión usa datos futuros: se decide al cierre de t y se opera después.
- Parámetros de las estrategias fijos en `config.py`; una variante es una versión nueva.
