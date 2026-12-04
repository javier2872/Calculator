"""Modelo de mercado de divisas: precios de los pares, valor de cada moneda, cruces, tipos e inflación por día.

- Fechas: solo los días en que todos los pares tienen precio (los mercados de divisas cotizan los mismos días).
- Valor de cada moneda en la moneda de referencia (`anchor`, USD por defecto), deducido de los pares disponibles:
  con EURUSD y USDJPY se obtienen EUR y JPY, y con ellos cualquier cruce (EURJPY = EUR / JPY).
- Tipos de interés e inflación (FRED, mensuales o trimestrales) se usan solo cuando ya estaban publicados.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date

from . import config


@dataclass
class FxMarket:
    dates: list[str]
    pairs: list[str]
    base: dict[str, str]
    quote: dict[str, str]
    cost: dict[str, float]  # coste por lado, en tanto por uno
    close: dict[str, list[float]]  # cierre de cada par por fecha
    currencies: list[str] = field(default_factory=list)
    value: dict[str, list[float]] = field(default_factory=dict)  # valor de cada moneda en `anchor`
    rate: dict[str, list] = field(default_factory=dict)  # tipo anual (%) conocido cada día (None si aún no)
    cpi: dict[str, list[float | None]] = field(default_factory=dict)  # índice de precios conocido cada día
    anchor: str = config.ANCHOR
    open: dict[str, list[float]] = field(default_factory=dict)  # apertura, máximo y mínimo de cada par
    high: dict[str, list[float]] = field(default_factory=dict)  # (para los patrones de velas)
    low: dict[str, list[float]] = field(default_factory=dict)

    def cross(self, base: str, quote: str) -> list[float]:
        """Precio de 1 `base` en `quote` cada día."""
        vb, vq = self.value[base], self.value[quote]
        return [b / q for b, q in zip(vb, vq)]


def _currency_values(dates: list[str], pairs: list[str], base: dict, quote: dict, close: dict, anchor: str) -> dict:
    """Recorre el grafo de pares desde `anchor` para expresar cada moneda en `anchor`."""
    links: dict[str, list] = {}
    for p in pairs:
        links.setdefault(base[p], []).append((p, quote[p], "base"))
        links.setdefault(quote[p], []).append((p, base[p], "quote"))
    if anchor not in links:
        anchor = sorted(links)[0] if links else anchor
    value = {anchor: [1.0] * len(dates)}
    todo = deque([anchor])
    while todo:
        cur = todo.popleft()
        for p, other, side in links.get(cur, []):
            if other in value:
                continue
            px = close[p]
            # side == "base": cur es la moneda base del par -> other es la quote: 1 base = px quote
            value[other] = (
                [v / x for v, x in zip(value[cur], px)] if side == "base" else [v * x for v, x in zip(value[cur], px)]
            )
            todo.append(other)
    return value


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, 1)


def known_by_date(
    dates: list[str], obs: list[tuple[str, float]], max_stale_months: int | None = None
) -> list[float | None]:
    """Valor conocido cada día. Las series mensuales/trimestrales se usan con el retraso de publicación de config.

    Con `max_stale_months`, el valor pasa a None si han pasado más de esos meses desde que se publicó la última
    observación sin que llegue otra (la serie ha dejado de actualizarse).
    """
    if not obs:
        return [None] * len(dates)
    obs = sorted(obs)
    ds = [date.fromisoformat(d) for d, _ in obs]
    gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
    typical = sorted(gaps)[len(gaps) // 2] if gaps else 30
    if typical >= 80:
        avail = [_add_months(d, config.QUARTERLY_LAG_MONTHS).isoformat() for d in ds]
    elif typical >= 25:
        avail = [_add_months(d, config.MONTHLY_LAG_MONTHS).isoformat() for d in ds]
    else:  # diaria: se conoce al día siguiente
        avail = [d.isoformat() + "~" for d in ds]  # '~' > cualquier dígito: disponible desde el día siguiente
    out: list[float | None] = []
    j, last, expires = 0, None, None
    for d in dates:
        while j < len(obs) and avail[j] <= d:
            last = obs[j][1]
            if max_stale_months is not None:
                expires = _add_months(date.fromisoformat(avail[j][:10]), max_stale_months + 1).isoformat()
            j += 1
        out.append(None if expires is not None and d >= expires else last)
    return out


def load_market(conn, pairs: list[str] | None = None, anchor: str = config.ANCHOR) -> FxMarket:
    rows = conn.execute("SELECT * FROM fx_pairs ORDER BY pair").fetchall()
    meta = {r["pair"]: r for r in rows if pairs is None or r["pair"] in pairs}
    series: dict[str, dict[str, float]] = {}
    ohl: dict[str, dict[str, tuple[float, float, float]]] = {}
    for p, r in meta.items():
        pts = conn.execute(
            "SELECT date, open, high, low, close FROM fx_daily WHERE pair_id = ? AND close > 0 ORDER BY date",
            (r["id"],),
        ).fetchall()
        if pts:
            series[p] = {x["date"]: x["close"] for x in pts}
            # sin apertura, máximo o mínimo se usa el cierre (vela sin cuerpo ni mechas: no da patrones)
            ohl[p] = {
                x["date"]: (x["open"] or x["close"], x["high"] or x["close"], x["low"] or x["close"]) for x in pts
            }
    use = sorted(series)
    dates = sorted(set.intersection(*[set(v) for v in series.values()])) if series else []
    close = {p: [series[p][d] for d in dates] for p in use}
    base = {p: meta[p]["base"] for p in use}
    quote = {p: meta[p]["quote"] for p in use}
    cost = {p: (meta[p]["cost_bp"] if meta[p]["cost_bp"] is not None else config.DEFAULT_COST_BP) / 10000 for p in use}
    m = FxMarket(dates, use, base, quote, cost, close, anchor=anchor)
    m.open = {p: [ohl[p][d][0] for d in dates] for p in use}
    m.high = {p: [ohl[p][d][1] for d in dates] for p in use}
    m.low = {p: [ohl[p][d][2] for d in dates] for p in use}
    m.value = _currency_values(dates, use, base, quote, close, anchor)
    m.anchor = next((c for c, v in m.value.items() if all(x == 1.0 for x in v)), anchor)
    m.currencies = sorted(m.value)
    stale = {"rate": config.MAX_STALE_MONTHS_RATE, "cpi": config.MAX_STALE_MONTHS_CPI}
    for kind, target in (("rate", m.rate), ("cpi", m.cpi)):
        for cur in m.currencies:
            obs = conn.execute(
                """SELECT o.date, o.value FROM macro_observations o JOIN macro_series s ON s.id = o.series_id
                   WHERE s.kind = ? AND s.currency = ? ORDER BY o.date""",
                (kind, cur),
            ).fetchall()
            target[cur] = known_by_date(dates, [(o["date"], o["value"]) for o in obs], stale[kind])
    return m
