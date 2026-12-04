"""Patrones de velas japonesas, con las reglas de Kaufman (*Trading Systems and Methods*, cap. 3,
"Implied strategies in candlestick charts" y "Quantifying candle formations").

Las reglas se fijaron antes de mirar resultados (norma del proyecto) y no se ajustan a los datos.
Cada patrón devuelve, para cada día t, +1 (señal alcista), −1 (bajista) o 0, usando solo datos hasta t.

- Cuerpo B = cierre − apertura (blanca si B > 0, negra si B < 0); cuerpo medio = media de |B| en 20 días.
- Envolvente: la vela de hoy, de color contrario a la de ayer, cubre con su cuerpo el cuerpo de ayer.
- Estrella de la mañana (de la tarde al revés): día 1 negro con cuerpo mayor que el medio, día 2 con cuerpo menor
  que el medio, día 3 blanco con cuerpo mayor que el medio (versión programada de Kaufman, sin exigir huecos).
- Martillo: mecha inferior ≥ 2 veces el cuerpo, mecha superior ≤ 10 % del rango, tras 5 días de caída (alcista).
  La misma forma tras 5 días de subida es el hombre colgado (bajista). Estrella fugaz: la forma invertida
  (mecha superior ≥ 2 cuerpos, inferior ≤ 10 % del rango) tras 5 días de subida (bajista).
  Kaufman describe estas formas sin números; el 2×, el 10 % y los 5 días son la definición habitual (Nison),
  fijada aquí antes de probar.
- Qstick (Chande): Q = media de 8 días del cuerpo; +1 si Q está por encima de su media de 8 días, −1 si por debajo.
- Momentum de cuerpos (14 días): 100 · suma de cuerpos blancos / (suma de blancos + suma de |negros|);
  +1 por encima de 70 (dominan las blancas), −1 por debajo de 20 (dominan las negras), 0 entre medias.
"""

from __future__ import annotations

from trading_core.indicators import sma

AVG_BODY_DAYS = 20
TREND_DAYS = 5
SHADOW_X_BODY = 2.0
SMALL_SHADOW = 0.10
QSTICK_DAYS = 8
BODY_MOM_DAYS = 14
BODY_MOM_HIGH = 70.0
BODY_MOM_LOW = 20.0
HOLD_DAYS = 5  # días que se mantiene la posición tras un patrón de giro


def _bodies(o: list[float], c: list[float]) -> list[float]:
    return [c[t] - o[t] for t in range(len(c))]


def _avg_body(o: list[float], c: list[float]) -> list[float | None]:
    return sma([abs(b) for b in _bodies(o, c)], AVG_BODY_DAYS)


def engulfing(o: list[float], h: list[float], low: list[float], c: list[float]) -> list[float]:
    out = [0.0] * len(c)
    for t in range(1, len(c)):
        b0, b1 = c[t - 1] - o[t - 1], c[t] - o[t]
        top0, bot0 = max(o[t - 1], c[t - 1]), min(o[t - 1], c[t - 1])
        top1, bot1 = max(o[t], c[t]), min(o[t], c[t])
        covers = top1 >= top0 and bot1 <= bot0 and abs(b1) > abs(b0)
        if covers and b0 < 0 < b1:
            out[t] = 1.0
        elif covers and b1 < 0 < b0:
            out[t] = -1.0
    return out


def stars(o: list[float], h: list[float], low: list[float], c: list[float]) -> list[float]:
    """Estrella de la mañana (+1) y de la tarde (−1)."""
    b, avg = _bodies(o, c), _avg_body(o, c)
    out = [0.0] * len(c)
    for t in range(2, len(c)):
        a = avg[t - 1]  # cuerpo medio conocido antes del patrón
        if a is None or a <= 0:
            continue
        big1, small2, big3 = abs(b[t - 2]) > a, abs(b[t - 1]) < a, abs(b[t]) > a
        if not (big1 and small2 and big3):
            continue
        if b[t - 2] < 0 < b[t]:
            out[t] = 1.0
        elif b[t] < 0 < b[t - 2]:
            out[t] = -1.0
    return out


def hammers(o: list[float], h: list[float], low: list[float], c: list[float]) -> list[float]:
    """Martillo (+1); hombre colgado y estrella fugaz (−1)."""
    out = [0.0] * len(c)
    for t in range(TREND_DAYS + 1, len(c)):
        rng = h[t] - low[t]
        if rng <= 0:
            continue
        body = abs(c[t] - o[t])
        lower = min(o[t], c[t]) - low[t]
        upper = h[t] - max(o[t], c[t])
        fell = c[t - 1] < c[t - 1 - TREND_DAYS]
        rose = c[t - 1] > c[t - 1 - TREND_DAYS]
        hammer_shape = lower >= SHADOW_X_BODY * body and upper <= SMALL_SHADOW * rng and lower > 0
        star_shape = upper >= SHADOW_X_BODY * body and lower <= SMALL_SHADOW * rng and upper > 0
        if hammer_shape and fell:
            out[t] = 1.0
        elif (hammer_shape and rose) or (star_shape and rose):
            out[t] = -1.0
    return out


def qstick(o: list[float], h: list[float], low: list[float], c: list[float]) -> list[float]:
    q = sma(_bodies(o, c), QSTICK_DAYS)
    qq = [x if x is not None else 0.0 for x in q]
    avg = sma(qq, QSTICK_DAYS)
    out = []
    for t in range(len(c)):
        if q[t] is None or avg[t] is None or t < 2 * QSTICK_DAYS - 2:
            out.append(0.0)
        else:
            out.append(1.0 if q[t] > avg[t] else (-1.0 if q[t] < avg[t] else 0.0))
    return out


def body_momentum(o: list[float], h: list[float], low: list[float], c: list[float]) -> list[float]:
    b = _bodies(o, c)
    out = [0.0] * len(c)
    for t in range(BODY_MOM_DAYS - 1, len(c)):
        w = b[t - BODY_MOM_DAYS + 1 : t + 1]
        up = sum(x for x in w if x > 0)
        down = -sum(x for x in w if x < 0)
        if up + down <= 0:
            continue
        v = 100 * up / (up + down)
        out[t] = 1.0 if v > BODY_MOM_HIGH else (-1.0 if v < BODY_MOM_LOW else 0.0)
    return out


def combine(*signals: list[float]) -> list[float]:
    """Une patrones de giro: el día en que solo hay señales de un sentido, ese sentido; si se contradicen, 0."""
    out = []
    for xs in zip(*signals):
        pos, neg = any(x > 0 for x in xs), any(x < 0 for x in xs)
        out.append(1.0 if pos and not neg else (-1.0 if neg and not pos else 0.0))
    return out


def hold(events: list[float], days: int = HOLD_DAYS) -> list[float]:
    """Convierte señales puntuales en posición: se mantiene `days` días; una señal contraria la invierte."""
    out, pos, left = [], 0.0, 0
    for e in events:
        if e != 0:
            pos, left = e, days
        elif left > 0:
            left -= 1
            if left == 0:
                pos = 0.0
        out.append(pos)
    return out
