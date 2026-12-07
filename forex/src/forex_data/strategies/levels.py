"""Soportes y resistencias: pivotes, niveles horizontales, Fibonacci y números redondos (2026-12-07).

Reglas fijadas ANTES de ver resultados (ver CLAUDE.md, "Decisiones"). Las mismas funciones sirven para velas
diarias y de 1 hora: cada función recibe listas de apertura, máximo, mínimo y cierre, y `days` (la fecha de cada
vela, 'AAAA-MM-DD', para agrupar los pivotes por día). Devuelven +1 (largo), 0 o −1 (corto) por vela, decididos
al cierre de esa vela y usando solo datos ya cerrados.

- Pivotes (del día anterior): P = (H+L+C)/3, R1 = 2P − L, S1 = 2P − H, R2 = P + (H − L), S2 = P − (H − L).
  1. Rebote: si una vela toca S1 (mínimo ≤ S1) y cierra por encima → largo; sale al cerrar ≥ P o < S2.
     Simétrico en R1 (corto; sale al cerrar ≤ P o > R2).
  2. Ruptura: cierre > R1 → largo; cierre < S1 → corto; sale al volver a cruzar P.
- Swings: máximo de giro en la vela k si supera a las 3 anteriores y no es superado por las 3 siguientes (mínimo,
  al revés; así un doble techo o doble suelo cuenta); se conoce en k+3.
- Tolerancia de toque: la mitad del rango medio (máximo − mínimo) de las últimas 14 velas.
  3. Niveles horizontales: soporte = dos o más mínimos de giro de la ventana a menos de una tolerancia entre sí
     (nivel = su media); resistencia igual con los máximos. Toca el soporte y cierra por encima → largo; toca la
     resistencia y cierra por debajo → corto; un cierre más allá de un nivel en más de una tolerancia (ruptura) →
     posición en el sentido de la ruptura. La posición se mantiene hasta la señal contraria.
  4. Fibonacci: tramo = último mínimo y último máximo de giro confirmados. Tramo alcista (el máximo es posterior):
     si el mínimo de la vela toca el 61,8 % de retroceso y cierra por encima → largo; objetivo: cierre ≥ máximo
     del tramo; stop: cierre < mínimo del tramo (100 %). Bajista, simétrico. Una entrada por tramo.
  5. Números redondos (cada `step`): toca un nivel desde arriba y cierra por encima → largo; desde abajo y cierra
     por debajo → corto; sale al moverse medio `step` a favor o en contra desde la entrada.
"""

from __future__ import annotations

SWING = 3
TOL_WINDOW = 14
TOL_FRACTION = 0.5
FIB_LEVEL = 0.618


def _prev_day_hlc(h, low, c, days):
    """Para cada vela: (H, L, C) del día anterior completo, o None si aún no hay."""
    out: list[tuple[float, float, float] | None] = []
    cur: list | None = None
    prev: tuple[float, float, float] | None = None
    for t, d in enumerate(days):
        if cur is None or cur[0] != d:
            if cur is not None:
                prev = (cur[1], cur[2], cur[3])
            cur = [d, h[t], low[t], c[t]]
        else:
            cur[1], cur[2], cur[3] = max(cur[1], h[t]), min(cur[2], low[t]), c[t]
        out.append(prev)
    return out


def _pivots(hlc):
    if hlc is None:
        return None
    hi, lo, cl = hlc
    p = (hi + lo + cl) / 3
    return p, 2 * p - lo, 2 * p - hi, p + (hi - lo), p - (hi - lo)  # P, R1, S1, R2, S2


def pivot_rebound(o, h, low, c, days):
    lv = [_pivots(x) for x in _prev_day_hlc(h, low, c, days)]
    pos, out = 0.0, []
    for t in range(len(c)):
        if lv[t] is not None:
            p, r1, s1, r2, s2 = lv[t]
            if pos > 0 and (c[t] >= p or c[t] < s2) or pos < 0 and (c[t] <= p or c[t] > r2):
                pos = 0.0
            if pos == 0:
                if low[t] <= s1 < c[t]:
                    pos = 1.0
                elif h[t] >= r1 > c[t]:
                    pos = -1.0
        out.append(pos)
    return out


def pivot_breakout(o, h, low, c, days):
    lv = [_pivots(x) for x in _prev_day_hlc(h, low, c, days)]
    pos, out = 0.0, []
    for t in range(len(c)):
        if lv[t] is not None:
            p, r1, s1, _, _ = lv[t]
            if pos > 0 and c[t] < p or pos < 0 and c[t] > p:
                pos = 0.0
            if pos == 0:
                if c[t] > r1:
                    pos = 1.0
                elif c[t] < s1:
                    pos = -1.0
        out.append(pos)
    return out


def _tolerance(h, low):
    out, s = [], 0.0
    for t in range(len(h)):
        s += h[t] - low[t]
        if t >= TOL_WINDOW:
            s -= h[t - TOL_WINDOW] - low[t - TOL_WINDOW]
        n = min(t + 1, TOL_WINDOW)
        out.append(TOL_FRACTION * s / n)
    return out


def swings(h, low):
    """Listas de (índice de la vela de giro, índice en que se conoce, precio) para máximos y para mínimos."""
    highs, lows = [], []
    for k in range(SWING, len(h) - SWING):
        before_h, after_h = h[k - SWING : k], h[k + 1 : k + SWING + 1]
        before_l, after_l = low[k - SWING : k], low[k + 1 : k + SWING + 1]
        # estrictamente por encima de las 3 anteriores y no por debajo de las 3 siguientes (un doble techo cuenta)
        if h[k] > max(before_h) and h[k] >= max(after_h):
            highs.append((k, k + SWING, h[k]))
        if low[k] < min(before_l) and low[k] <= min(after_l):
            lows.append((k, k + SWING, low[k]))
    return highs, lows


def _clusters(prices, tol):
    """Niveles con dos o más precios a menos de `tol` entre sí (media del grupo)."""
    levels, ps = [], sorted(prices)
    i = 0
    while i < len(ps):
        j = i
        while j + 1 < len(ps) and ps[j + 1] - ps[i] <= tol:
            j += 1
        if j > i:
            levels.append(sum(ps[i : j + 1]) / (j - i + 1))
        i = j + 1
    return levels


def horizontal_levels(o, h, low, c, days, lookback: int):
    from collections import deque

    highs, lows = swings(h, low)
    tol = _tolerance(h, low)
    win_h: deque = deque()
    win_l: deque = deque()
    hi_i = lo_i = 0
    pos, out = 0.0, []
    for t in range(len(c)):
        while hi_i < len(highs) and highs[hi_i][1] <= t:  # swings ya confirmados
            win_h.append(highs[hi_i])
            hi_i += 1
        while lo_i < len(lows) and lows[lo_i][1] <= t:
            win_l.append(lows[lo_i])
            lo_i += 1
        while win_h and win_h[0][0] <= t - lookback:  # fuera de la ventana
            win_h.popleft()
        while win_l and win_l[0][0] <= t - lookback:
            win_l.popleft()
        sup = _clusters([p for _, _, p in win_l], tol[t])
        res = _clusters([p for _, _, p in win_h], tol[t])
        signal = 0.0
        if any(c[t] > r + tol[t] for r in res):
            signal = 1.0  # ruptura de resistencia
        elif any(c[t] < s_ - tol[t] for s_ in sup):
            signal = -1.0  # ruptura de soporte
        elif any(low[t] <= s_ + tol[t] and c[t] > s_ for s_ in sup):
            signal = 1.0  # rebote en soporte
        elif any(h[t] >= r - tol[t] and c[t] < r for r in res):
            signal = -1.0  # rebote en resistencia
        if signal:
            pos = signal
        out.append(pos)
    return out


def fibonacci(o, h, low, c, days):
    highs, lows = swings(h, low)
    pos, out = 0.0, []
    used_leg: tuple[int, int] | None = None
    leg: tuple[float, float] | None = None  # (máximo, mínimo) del tramo de la posición abierta
    hi_i = lo_i = 0
    last_hi = last_lo = None
    for t in range(len(c)):
        while hi_i < len(highs) and highs[hi_i][1] <= t:
            last_hi, hi_i = highs[hi_i], hi_i + 1
        while lo_i < len(lows) and lows[lo_i][1] <= t:
            last_lo, lo_i = lows[lo_i], lo_i + 1
        if pos != 0 and leg is not None:
            top, bottom = leg
            if pos > 0 and (c[t] >= top or c[t] < bottom) or pos < 0 and (c[t] <= bottom or c[t] > top):
                pos = 0.0
        if pos == 0 and last_hi and last_lo:
            top, bottom = last_hi[2], last_lo[2]
            key = (last_hi[0], last_lo[0])
            if top > bottom and key != used_leg:
                if last_hi[0] > last_lo[0]:  # tramo alcista: retroceso hacia abajo
                    level = top - FIB_LEVEL * (top - bottom)
                    if low[t] <= level < c[t] and c[t] > bottom:
                        pos, used_leg, leg = 1.0, key, (top, bottom)
                else:  # tramo bajista: retroceso hacia arriba
                    level = bottom + FIB_LEVEL * (top - bottom)
                    if h[t] >= level > c[t] and c[t] < top:
                        pos, used_leg, leg = -1.0, key, (top, bottom)
        out.append(pos)
    return out


def round_numbers(o, h, low, c, days, step: float):
    pos, entry, out = 0.0, 0.0, []
    for t in range(len(c)):
        if pos != 0 and abs(c[t] - entry) >= step / 2:
            pos = 0.0
        if pos == 0:
            below = (c[t] // step) * step  # nivel redondo inmediatamente por debajo del cierre
            above = below + step
            if low[t] <= below < c[t] and o[t] > below:
                pos, entry = 1.0, c[t]
            elif h[t] >= above > c[t] and o[t] < above:
                pos, entry = -1.0, c[t]
        out.append(pos)
    return out


def round_step(pair: str) -> float:
    return 0.5 if pair.endswith("JPY") else 0.005
