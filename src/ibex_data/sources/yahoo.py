"""Yahoo Finance: segunda fuente, solo para contrastar los datos de IB."""

from __future__ import annotations

import time
from datetime import date, datetime, timezone


def parse_yahoo_chart(payload: dict) -> list[dict]:
    """Interpreta la respuesta JSON del endpoint de gráficos de Yahoo Finance.

    Yahoo da el cierre ajustado solo por splits (`close`) y por splits y dividendos (`adjclose`).
    Las fechas de las barras diarias de bolsas europeas caen el mismo día en UTC.
    """
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise LookupError(f"Yahoo: {chart['error'].get('description') or chart['error']}")
    results = chart.get("result") or []
    if not results:
        return []
    res = results[0]
    stamps = res.get("timestamp") or []
    quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    adj = (((res.get("indicators") or {}).get("adjclose") or [{}])[0]).get("adjclose") or []

    def at(series, i):
        return series[i] if series and i < len(series) else None

    rows = []
    for i, ts in enumerate(stamps):
        close = at(quote.get("close"), i)
        if close is None:  # Yahoo incluye días sin datos con valores nulos
            continue
        volume = at(quote.get("volume"), i)
        rows.append(
            {
                "date": datetime.fromtimestamp(ts, timezone.utc).date(),
                "open": at(quote.get("open"), i),
                "high": at(quote.get("high"), i),
                "low": at(quote.get("low"), i),
                "close": close,
                "adj_close": at(adj, i),
                "volume": int(volume) if volume is not None else None,
            }
        )
    return rows


def _http_get_json(url: str, timeout: int = 30) -> dict:
    import json
    from urllib.request import Request, urlopen

    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (ibex-data research script)"})  # noqa: S310 - URL fija de Yahoo
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL fija de Yahoo
        return json.loads(resp.read().decode("utf-8"))


class YahooSource:
    """Histórico diario de Yahoo Finance, sin librerías externas (solo la biblioteca estándar).

    Es un servicio no oficial: puede cambiar o limitar el acceso sin aviso. Se usa solo
    para contrastar los datos de IB, no como fuente principal.
    """

    name = "yahoo"
    volume_scope = "unknown"
    URL = (
        "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        "?period1={p1}&period2={p2}&interval=1d&events=history&includeAdjustedClose=true"
    )

    def __init__(self, fetch_json=None, pause_seconds: float = 1.5):
        self._fetch_json = fetch_json or _http_get_json
        self.pause_seconds = pause_seconds

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def fetch_daily(self, symbol: str, start: date, end: date) -> list[dict]:
        p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
        p2 = int(datetime(end.year, end.month, end.day, tzinfo=timezone.utc).timestamp()) + 86400
        payload = self._fetch_json(self.URL.format(symbol=symbol, p1=p1, p2=p2))
        time.sleep(self.pause_seconds)
        return [r for r in parse_yahoo_chart(payload) if start <= r["date"] <= end]
