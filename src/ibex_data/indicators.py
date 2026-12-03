"""Indicadores técnicos en Python puro (sin pandas). Todos son causales: el valor del día t solo
usa datos hasta t. Los huecos iniciales (sin datos suficientes) se devuelven como None."""

from __future__ import annotations


def ema(values: list, n: int) -> list:
    """Media móvil exponencial con semilla = media simple de los n primeros valores (como TA-Lib).

    Admite None al principio (por ejemplo, la línea MACD antes de existir)."""
    out: list = [None] * len(values)
    start = next((i for i, v in enumerate(values) if v is not None), None)
    if start is None or start + n > len(values):
        return out
    seed_end = start + n - 1
    out[seed_end] = sum(values[start : start + n]) / n
    alpha = 2.0 / (n + 1)
    for i in range(seed_end + 1, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


def macd(values: list, fast: int = 12, slow: int = 26, signal: int = 9):
    """Devuelve (línea MACD, línea de señal, histograma)."""
    ef, es = ema(values, fast), ema(values, slow)
    line = [f - s if f is not None and s is not None else None for f, s in zip(ef, es)]
    sig = ema(line, signal)
    hist = [m - s if m is not None and s is not None else None for m, s in zip(line, sig)]
    return line, sig, hist


def rsi(values: list, n: int = 14) -> list:
    """RSI con suavizado de Wilder. Sin pérdidas -> 100; sin movimiento alguno -> 50."""
    out: list = [None] * len(values)
    if len(values) <= n:
        return out
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    avg_gain = sum(max(c, 0.0) for c in changes[:n]) / n
    avg_loss = sum(max(-c, 0.0) for c in changes[:n]) / n

    def value(g, l):
        if g == 0 and l == 0:
            return 50.0
        if l == 0:
            return 100.0
        return 100.0 - 100.0 / (1.0 + g / l)

    out[n] = value(avg_gain, avg_loss)
    for i in range(n + 1, len(values)):
        c = changes[i - 1]
        avg_gain = (avg_gain * (n - 1) + max(c, 0.0)) / n
        avg_loss = (avg_loss * (n - 1) + max(-c, 0.0)) / n
        out[i] = value(avg_gain, avg_loss)
    return out


def sma(series: list, n: int) -> list:
    """Media móvil simple; None hasta tener n valores."""
    out, s = [None] * len(series), 0.0
    for t, x in enumerate(series):
        s += x
        if t >= n:
            s -= series[t - n]
        if t >= n - 1:
            out[t] = s / n
    return out
