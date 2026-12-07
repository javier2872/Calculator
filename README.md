# Calculator · investigación y trading sistemático

Repositorio con los proyectos de investigación de mercados de Javier Piña Lancho.

| Carpeta | Proyecto | Qué hace |
|---|---|---|
| [`core/`](core/README.md) | **trading_core** | Código compartido: indicadores, SQLite, fuentes de datos (IB, FRED, MetalCharts, CSV) y métricas de backtest |
| [`ibex/`](ibex/README.md) | **ibex-research** (`ibex-data`) | Datos del Ibex 35, cruces del euro y macro; estrategias A (MACD + RSI) y B (momentum + filtro del Ibex + control de volatilidad) |
| [`forex/`](forex/README.md) | **forex-research** (`forex-data`) | Divisas del G10 (diario y por horas): 74 estrategias y análisis de ciclos. **Aparcado**: ninguna estrategia válida |
| [`sp500/`](sp500/README.md) | **sp500-research** (`sp500-data`) | S&P 500 con composición histórica (sin sesgo de supervivencia) y precios ajustados de IB; laboratorio como el del Ibex |

Cada proyecto es un paquete Python independiente, con sus tests, documentación, scripts de investigación y bitácora
(`CLAUDE.md`). La CI de GitHub (`.github/workflows/ci.yml`) comprueba cada proyecto en Windows y Linux.

## Instalación

```powershell
git clone https://github.com/javier2872/Calculator.git
cd Calculator
python -m venv .venv
.venv\Scripts\activate             # Linux/macOS: source .venv/bin/activate
pip install -e core -e "ibex[ib,dev]" -e "forex[ib,dev]" -e "sp500[ib,dev]"
pre-commit install
```

Esto es investigación con datos históricos, no una recomendación de inversión.
