# Investigación de divisas

Esto es análisis de datos históricos, no una recomendación de inversión.

## 2026-12-03 · Primer análisis (5 monedas, sin carry salvo EUR/USD)

Datos: los cuatro cruces del euro del proyecto del Ibex (EUR/USD, EUR/GBP, EUR/JPY, EUR/CNH, 2016-2026) y los seis
cruces que se deducen de ellos. Costes de 0,02-0,03 % por lado. Elección con 2018-2021 y validación con 2022-2026.
Scripts: `research/lab_fx.py` y `research/relaciones_fx.py`.

| Familia | Mejor estrategia | Sharpe 2018-2026 (antes → después de 2022) |
|---|---|---|
| Carry EUR/USD (diferencial BCE − Fed) | — | 0,35 (0,42 → 0,30) |
| Reversión a la media | Bollinger 20,2 | 0,34 (0,19 → 0,45) |
| Osciladores | RSI 14 | 0,20 |
| Tendencia | Momentum 12 meses | 0,13 (casi todas pierden: MACD −0,63, Supertrend −0,54) |
| Momentum entre monedas | 12-1 | 0,04 |

- Ninguna supera el listón de la suerte (Sharpe 0,54 con 23 pruebas).
- Al revés que en el Ibex: en estas divisas la tendencia pierde y la reversión gana un poco.
- Volatilidad de los pares: 5-9 % anual (las acciones del Ibex, ~18 %).
- Relaciones (correlación semanal): GBP/JPY y GBP/USD con el Ibex +0,37/+0,39; oro con EUR/USD y GBP/USD +0,38 y
  con USD/JPY −0,33; petróleo y gas casi nada (no hay monedas de países petroleros).
- Hipótesis a confirmar: tras un mes de subida del Ibex, la libra tiende a bajar el mes siguiente (GBP/CNH t = −3,2,
  GBP/USD −2,5, EUR/GBP +2,2). 6 de 50 pruebas significativas frente a ~2 esperables por azar.

### Prueba del paquete con esos datos (`forex-data lab`, 4 pares EUR, tipos BCE y Fed)

Mismo patrón: reversión ligeramente positiva (estocástico 0,36, Bollinger 0,31, reversión entre monedas 0,30) y
tendencia negativa (MACD −0,67, KAMA −0,66, Supertrend −0,60). Carry y valor sin datos suficientes.

## Limitación de los datos de inflación (2026-12-04)

La OCDE dejó de actualizar en FRED sus índices de precios: los de GBP, CAD, AUD y NZD llegan hasta el primer
trimestre de 2025 (JPY, probablemente igual). Las series de Eurostat (EUR, CHF, NOK, SEK) y el IPC de EE. UU. siguen
al día. Como un dato antiguo se descarta a los 6 meses, desde finales de 2025 la estrategia de valor solo compara
USD, EUR, CHF, NOK y SEK. Las bases de los índices (2015 = 100, 2025 = 100...) no importan: la estrategia compara
cada moneda con su propia media de 5 años. Afecta solo a la estrategia de valor; carry y momentum no usan inflación.

## Pendiente con los datos del G10

1. Repetir el laboratorio con las 10 monedas y los 9 pares frente al dólar.
2. Carry, carry + momentum y valor (PPP) con los tipos y la inflación de FRED.
3. Confirmar o descartar la hipótesis de la libra con más monedas y años.
