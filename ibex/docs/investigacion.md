# Investigación de estrategias (diciembre de 2026)

Resultados provisionales: universo de los 35 valores actuales del Ibex (sesgo de supervivencia, que favorece sobre
todo al momentum) y solo 9 años de datos (2017-2026). Esto es análisis de datos históricos, no una recomendación
de inversión.

## Metodología

- Precios ajustados de `prices_best`, con arrastre del último cierre en días sin dato.
- Decisión al cierre de t, ejecución al cierre de t+1; la posición cuenta desde la rentabilidad de t+2.
- Costes de 0,1 % por lado sobre la rotación.
- Estrategias por valor: una porción 1/N por acción (liquidez si no está dentro). Rankings: 10 valores a partes
  iguales, rebalanceo a fin de mes.
- Elección con 2018-2021 y validación con 2022-2026.
- Sharpe deflactado (Bailey y López de Prado, 2014) con N = número total de estrategias probadas: probabilidad de
  que el Sharpe supere lo que daría la suerte. Con 40 pruebas, la mejor tendría Sharpe 0,78 solo por azar.

## Resultados principales (2018-2026)

| Estrategia | Anual | Sharpe | Caída máx. | Covid | Sharpe 18-21 → 22-26 | Prob. real |
|---|---|---|---|---|---|---|
| Comprar y mantener (35 a partes iguales) | 14,6 % | 0,85 | −39,9 % | −39,5 % | 0,53 → 1,21 | — |
| Momentum 12-1 (10 mejores) | 22,8 % | 1,15 | −35,9 % | −35,4 % | 0,95 → 1,32 | 85 % |
| Momentum + filtro Ibex > media 200 | 17,9 % | 1,08 | −20,8 % | −9,4 % | 0,79 → 1,27 | 81 % |
| **Momentum + filtro Ibex + control de volatilidad (estrategia B)** | 13,5 % | 0,98 | −16,7 % | −9,4 % | 0,76 → 1,13 | 72 % |
| Momentum ponderado por igual riesgo | 20,1 % | 1,08 | −36,1 % | −35,6 % | 0,76 → 1,34 | 80 % |
| Momentum + filtro EUR/USD | 15,1 % | 1,19 | −16,3 % | 0,0 % | 1,37 → 1,09 | 88 % |
| Media 200 por valor | 7,7 % | 0,81 | −15,2 % | −14,0 % | 0,57 → 0,98 | 58 % |
| Estrategia A (MACD + RSI) | 6,1 % | 0,68 | −18,9 % | −5,6 % | 0,58 → 0,81 | 42 % |
| Efecto fin de mes (Kaufman) | 4,0 % | 0,54 | −18,3 % | −4,0 % | 1,47 → −0,25 | 24 % |
| Pairs trading por cointegración | 2,1 % | 0,35 | −18,7 % | −3,2 % | 0,03 → 0,86 | 10 % |

Sin valor en estos datos: reversión a la media (RSI(2), Bollinger, IBS, estocástico), osciladores de volumen (OBV,
Chaikin, MFI), picos de volumen, momentum largo-corto, KAMA, Elder (Force Index, Triple Screen), Ichimoku, Supertrend.

## Divisas, materias primas y volumen

- Relaciones simultáneas (correlación semanal): Repsol-Brent +0,42; bancos-EUR/JPY +0,30 a +0,38; eléctricas frente
  al gas europeo −0,20 a −0,23. No anticipan el mes siguiente (24 pruebas, ninguna significativa).
- Un modelo walk-forward con MACD, RSI, divisas y materias primas no ordena las acciones mejor que el azar; añadir
  divisas y materias lo empeora (de 16,6 % a 10,2 % anual).
- Filtro EUR/USD: el mejor de 2018-2021 y el 16.º en 2022-2026 (suerte). El filtro del propio Ibex se mantiene.
- El volumen sí sube los días de grandes movimientos (Repsol +23 % con el Brent, bancos +21 % con el EUR/USD), pero
  no indica la dirección del precio.

## Conclusiones

1. Solo el momentum se mantiene en los dos periodos; ninguna estrategia llega al 95 % de probabilidad real.
2. Las técnicas de riesgo (filtro de mercado, control de volatilidad, igual riesgo) reducen las caídas sin cambiar
   el fondo de la estrategia.
3. Prioridades para mejorar: composición histórica del Ibex (sesgo de supervivencia) y más historia (2008, 2011-2012).

Los scripts que generan estas cifras están en `research/`.
