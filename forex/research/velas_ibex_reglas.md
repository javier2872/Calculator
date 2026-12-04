# Hipótesis: las velas funcionan al revés (fijado 2026-12-04, ANTES de ver resultados en el Ibex)

Origen: en divisas G10 (forex 0.2.0) Qstick 8/8 perdió Sharpe -0,81 y momentum de cuerpos 14 (70/20) -0,68.
Hipótesis: invertidas (señal de reversión) ganan. Prueba independiente en otro mercado: las 35 acciones del Ibex.

Reglas (las mismas funciones de forex/src/forex_data/strategies/candles.py, sin tocar parámetros):
- Velas por acción con precios ajustados: apertura, máximo y mínimo × (adj_close / close) del mismo día.
- 10 pruebas: 5 patrones (envolvente, estrellas, martillo/estrella fugaz, Qstick, momentum de cuerpos)
  en sentido clásico y en sentido invertido. Patrones de giro mantenidos 5 días.
- Largo y corto, 1/N del capital por acción (N = 35). Metodología del Ibex: decisión al cierre de t, se opera en
  t+1, cuenta desde la rentabilidad de t+2; 0,1 % por lado sobre la rotación.
- Evaluado 2018-01-01 a 2026-12-01; elección antes de 2022, validación desde 2022. Sharpe deflactado con N = 10.
- Hipótesis CONFIRMADA solo si Qstick invertido o momentum de cuerpos invertido: Sharpe > 0 antes y después de
  2022 y probabilidad real >= 95 %. Diagnóstico aparte (no decide): mismo cálculo sin costes y solo en largo.
fijado 2026-12-04T11:41:20Z
