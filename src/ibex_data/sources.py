"""Fuentes de datos: Interactive Brokers, FRED, MetalCharts, Yahoo y CSV."""
from __future__ import annotations

import csv
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional


def _to_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:10] if "-" in text else text[:8], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Fecha no reconocida: {value!r}")


def adjusted_duration(start: date, today: date) -> str:
    """Duración IB para pedir ADJUSTED_LAST desde `start` hasta hoy.

    IB no admite fecha final con ADJUSTED_LAST: hay que pedir siempre "hasta hoy"
    y cubrir el rango con la duración.
    """
    days = (today - start).days + 5
    if days <= 365:
        return f"{max(days, 1)} D"
    return f"{-(-days // 365)} Y"


class IBKRSource:
    """Histórico diario desde IB Gateway o TWS.

    Requiere `pip install ib_async` y IB Gateway/TWS abierto con sesión iniciada.
    Pide dos series: TRADES (sin ajustar, con volumen, por tramos de 1 año) y ADJUSTED_LAST
    (ajustado, en una sola petición hasta hoy: IB no admite fecha final con esta serie).
    """

    name = "ibkr"
    volume_scope = "unknown"  # comprueba si el volumen es solo BME o consolidado

    def __init__(self, host: str, port: int, client_id: int, primary_exchange: str,
                 pacing_seconds: float = 11, chunk_years: int = 1):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.primary_exchange = primary_exchange
        self.pacing_seconds = pacing_seconds
        self.chunk_years = chunk_years
        self.ib = None

    def connect(self) -> None:
        from ib_async import IB  # import tardío: solo hace falta con IB

        self.ib = IB()
        self.ib.connect(self.host, self.port, clientId=self.client_id)

    def close(self) -> None:
        if self.ib is not None:
            self.ib.disconnect()
            self.ib = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()

    def _split_symbol(self, symbol: str) -> tuple[str, str]:
        """'MT@AEB' -> ('MT', 'AEB'). Sin '@' se usa la bolsa por defecto (config)."""
        if "@" in symbol:
            sym, exchange = symbol.split("@", 1)
            return sym.strip(), exchange.strip() or self.primary_exchange
        return symbol, self.primary_exchange

    def _contract(self, symbol: str):
        from ib_async import Stock

        symbol, exchange = self._split_symbol(symbol)
        contract = Stock(symbol, "SMART", "EUR", primaryExchange=exchange)
        qualified = [c for c in self.ib.qualifyContracts(contract) if c is not None]
        if not qualified:
            raise LookupError(
                f"IB no reconoce {symbol} en {exchange}. "
                f"Busca el símbolo correcto con: ibex-data find-symbol <texto>")
        return qualified[0]

    def search_symbols(self, text: str) -> list[dict]:
        """Busca valores en IB por texto (nombre o símbolo). Solo acciones."""
        found = []
        for desc in self.ib.reqMatchingSymbols(text) or []:
            c = desc.contract
            if c.secType != "STK":
                continue
            found.append({
                "symbol": c.symbol,
                "primary_exchange": c.primaryExchange,
                "currency": c.currency,
                "name": getattr(c, "description", "") or "",
            })
        return found

    def _bars(self, contract, end: date, what: str):
        bars = self.ib.reqHistoricalData(
            contract,
            endDateTime=end,
            durationStr=f"{self.chunk_years} Y",
            barSizeSetting="1 day",
            whatToShow=what,
            useRTH=True,
            formatDate=1,
        )
        time.sleep(self.pacing_seconds)
        return bars or []

    def _adjusted_bars(self, contract, start: date):
        """ADJUSTED_LAST con fecha final vacía (IB no admite otra) y duración que cubre el rango.

        Si IB no responde con el rango completo, se reintenta con 1 año.
        """
        durations = [adjusted_duration(start, date.today())]
        if durations[0] != "1 Y":
            durations.append("1 Y")
        for duration in durations:
            bars = self.ib.reqHistoricalData(
                contract, endDateTime="", durationStr=duration, barSizeSetting="1 day",
                whatToShow="ADJUSTED_LAST", useRTH=True, formatDate=1,
            )
            time.sleep(self.pacing_seconds)
            if bars:
                return bars
        return []

    def fetch_daily(self, symbol: str, start: date, end: date) -> list[dict]:
        contract = self._contract(symbol)
        trades: dict[date, object] = {}
        adjusted: dict[date, object] = {}
        cursor = end
        while cursor >= start:
            for bar in self._bars(contract, cursor, "TRADES"):
                d = _to_date(bar.date)
                if start <= d <= end:
                    trades[d] = bar
            cursor -= timedelta(days=360 * self.chunk_years)  # solape pequeño a propósito
        for bar in self._adjusted_bars(contract, start):
            d = _to_date(bar.date)
            if start <= d <= end:
                adjusted[d] = bar
        rows = []
        for d in sorted(trades):
            bar = trades[d]
            adj = adjusted.get(d)
            rows.append({
                "date": d,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "adj_close": adj.close if adj is not None else None,
                "volume": int(bar.volume) if bar.volume is not None and bar.volume >= 0 else None,
            })
        return rows


class IBKRFxSource(IBKRSource):
    """Histórico diario de divisas (IDEALPRO). Sin volumen; precios MIDPOINT.

    El par se pide como Forex(símbolo=base, moneda=quote), p. ej. EUR + USD.
    Comprueba que tu cuenta tiene permiso para EUR/CNH antes de la descarga completa.
    """

    name = "ibkr_fx"
    volume_scope = "none"

    def _contract(self, pair: str):
        from ib_async import Contract

        base, quote = pair[:3], pair[3:]
        contract = Contract(secType="CASH", symbol=base, currency=quote, exchange="IDEALPRO")
        qualified = self.ib.qualifyContracts(contract)
        if not qualified:
            raise LookupError(f"IB no reconoce el par {pair}")
        return qualified[0]

    def fetch_daily(self, pair: str, start: date, end: date) -> list[dict]:
        contract = self._contract(pair)
        bars: dict[date, object] = {}
        cursor = end
        while cursor >= start:
            for bar in self._fx_bars(contract, cursor):
                d = _to_date(bar.date)
                if start <= d <= end:
                    bars[d] = bar
            cursor -= timedelta(days=360 * self.chunk_years)
        return [{"date": d, "open": b.open, "high": b.high, "low": b.low, "close": b.close}
                for d, b in sorted(bars.items())]

    def _fx_bars(self, contract, end: date):
        bars = self.ib.reqHistoricalData(
            contract, endDateTime=end, durationStr=f"{self.chunk_years} Y",
            barSizeSetting="1 day", whatToShow="MIDPOINT", useRTH=False, formatDate=1,
        )
        time.sleep(self.pacing_seconds)
        return bars or []


def parse_fred_csv(text: str) -> list[tuple]:
    """Interpreta el CSV público de FRED (primera columna fecha, segunda valor; '.' = sin dato)."""
    import io

    rows = []
    reader = csv.reader(io.StringIO(text))
    next(reader, None)  # cabecera
    for rec in reader:
        if len(rec) < 2:
            continue
        raw = rec[1].strip()
        if raw in ("", "."):
            continue
        rows.append((_to_date(rec[0]), float(raw)))
    return rows


def fetch_fred(provider_id: str, timeout: int = 30) -> list[tuple]:
    """Descarga una serie de FRED sin clave (endpoint CSV público)."""
    from urllib.request import urlopen

    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={provider_id}"
    with urlopen(url, timeout=timeout) as resp:  # noqa: S310 - URL fija de FRED
        return parse_fred_csv(resp.read().decode("utf-8"))


def parse_metalcharts_csv(text: str) -> list[tuple]:
    """Interpreta un CSV anual de MetalCharts (date, open, high, low, close) y devuelve (fecha, cierre)."""
    import io

    reader = csv.reader(io.StringIO(text))
    header = [h.strip().lower() for h in next(reader, [])]
    if "date" not in header or "close" not in header:
        raise ValueError(f"Cabecera inesperada en MetalCharts: {header}")
    i_date, i_close = header.index("date"), header.index("close")
    rows = []
    for rec in reader:
        if len(rec) <= max(i_date, i_close):
            continue
        raw = rec[i_close].strip()
        if raw:
            rows.append((_to_date(rec[i_date]), float(raw)))
    return rows


def _http_get_text(url: str, timeout: int = 30) -> str:
    from urllib.request import Request, urlopen

    req = Request(url, headers={"User-Agent": "ibex-data/0.1"})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL fija de MetalCharts
        return resp.read().decode("utf-8")


def fetch_metalcharts(provider_id: str, first_year: Optional[int] = None, last_year: Optional[int] = None,
                      get=None, pause_seconds: Optional[float] = None) -> list[tuple]:
    """Descarga los CSV anuales de MetalCharts (p. ej. provider_id='xauusd' para el oro) y los une.

    Un año que no existe (404) se salta; si no llega ningún dato, es un error.
    """
    from urllib.error import HTTPError

    from . import config

    first_year = config.METALCHARTS_FIRST_YEAR if first_year is None else first_year
    last_year = date.today().year if last_year is None else last_year
    pause = config.METALCHARTS_PAUSE_SECONDS if pause_seconds is None else pause_seconds
    get = get or _http_get_text
    rows = []
    for year in range(first_year, last_year + 1):
        url = f"https://metalcharts.org/data/{provider_id}-daily-{year}.csv"
        try:
            rows.extend(parse_metalcharts_csv(get(url)))
        except HTTPError as exc:
            if exc.code != 404:
                raise
        if pause and year < last_year:
            time.sleep(pause)
    if not rows:
        raise ValueError(f"MetalCharts no devolvió datos para {provider_id}")
    return sorted(set(rows))


def load_macro_csv(path) -> list[tuple]:
    """CSV con columnas: date, value."""
    out = []
    with open(Path(path), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            v = (r.get("value") or "").strip()
            if v and v != ".":
                out.append((_to_date(r["date"]), float(v)))
    return out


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
        rows.append({
            "date": datetime.fromtimestamp(ts, timezone.utc).date(),
            "open": at(quote.get("open"), i),
            "high": at(quote.get("high"), i),
            "low": at(quote.get("low"), i),
            "close": close,
            "adj_close": at(adj, i),
            "volume": int(volume) if volume is not None else None,
        })
    return rows


def _http_get_json(url: str, timeout: int = 30) -> dict:
    import json
    from urllib.request import Request, urlopen

    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (ibex-data research script)"})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL fija de Yahoo
        return json.loads(resp.read().decode("utf-8"))


class YahooSource:
    """Histórico diario de Yahoo Finance, sin librerías externas (solo la biblioteca estándar).

    Es un servicio no oficial: puede cambiar o limitar el acceso sin aviso. Se usa solo
    para contrastar los datos de IB, no como fuente principal.
    """

    name = "yahoo"
    volume_scope = "unknown"
    URL = ("https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           "?period1={p1}&period2={p2}&interval=1d&events=history&includeAdjustedClose=true")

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


def _num(value: Optional[str]) -> Optional[float]:
    value = (value or "").strip()
    return float(value) if value else None


def load_csv_rows(path) -> list[dict]:
    """Lee un CSV con columnas: date, open, high, low, close, adj_close, volume."""
    rows = []
    with open(Path(path), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            volume = _num(r.get("volume"))
            rows.append({
                "date": _to_date(r["date"]),
                "open": _num(r.get("open")),
                "high": _num(r.get("high")),
                "low": _num(r.get("low")),
                "close": _num(r.get("close")),
                "adj_close": _num(r.get("adj_close")),
                "volume": int(volume) if volume is not None else None,
            })
    return rows
