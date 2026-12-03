"""Estrategia A: "tendencia confirmada" (MACD + RSI).

- Compra: el MACD cruza al alza su línea de señal (histograma de <= 0 a > 0) y RSI < rsi_max_buy.
- Venta: el MACD cruza a la baja su línea de señal (histograma de >= 0 a < 0).
- Resto: mantener. Un RSI > 70 o < 30 se guarda como información (rsi_flag), no es señal.
"""

from __future__ import annotations


def rsi_flag(value, high: float = 70.0, low: float = 30.0):
    if value is None:
        return None
    if value > high:
        return "sobrecompra"
    if value < low:
        return "sobreventa"
    return None


def generate(dates: list, hist: list, rsi_values: list, params: dict) -> list[dict]:
    """Devuelve las señales (solo 'buy' y 'sell') sobre series ya calculadas, día a día."""
    out = []
    for i in range(1, len(dates)):
        h0, h1 = hist[i - 1], hist[i]
        if h0 is None or h1 is None:
            continue
        if h0 <= 0 < h1:
            r = rsi_values[i]
            if r is not None and r < params["rsi_max_buy"]:
                out.append({"index": i, "date": dates[i], "signal": "buy"})
        elif h0 >= 0 > h1:
            out.append({"index": i, "date": dates[i], "signal": "sell"})
    return out
