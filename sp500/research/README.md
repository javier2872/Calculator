# Scripts de investigación (S&P 500)

Carpeta para los scripts del análisis del S&P 500 (laboratorio de estrategias, comparaciones, pruebas de
hipótesis). No forman parte del paquete `sp500_data`: son de solo lectura y trabajan siempre sobre una **copia** de
`data/sp500_data.db`. Las reglas de cada prueba se fijan por escrito antes de ver resultados.

| Script | Qué hace | Uso |
|---|---|---|
| `laboratorio.py` | Laboratorio de 20 estrategias (las del Ibex que se calculan con cierres y volumen) con la composición histórica, costes de IB para EE. UU. y resultado en euros; elección 2018-2021, validación 2022-2026 y Sharpe deflactado. Resultado (2026-12-07): ninguna supera de forma convincente a comprar y mantener SPY; la estrategia B no funciona aquí | `python research/laboratorio.py copia_sp500_data.db copia_fx_data.db [capital_eur]` (necesita numpy; el EUR/USD sale de una copia de `forex/data/fx_data.db`) |
