"""Interactive Brokers (IB Gateway o TWS): acciones y divisas."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .common import _to_date


def _utc_hour(x: Any) -> datetime | None:
    """Fecha y hora de una vela de IB en UTC sin zona (None si es una fecha sin hora)."""
    if isinstance(x, datetime):
        return (x.astimezone(timezone.utc) if x.tzinfo else x).replace(tzinfo=None)
    if isinstance(x, str) and x.isdigit() and len(x) >= 9:  # segundos desde 1970 (formatDate=2 en bruto)
        return datetime.fromtimestamp(int(x), timezone.utc).replace(tzinfo=None)
    return None


def _price(x: Any) -> float | None:
    """Precio como float. IB puede devolver Decimal, que SQLite no sabe guardar."""
    return float(x) if x is not None else None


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

    `currency`: moneda de cotización (EUR para el Ibex, USD para EE. UU.). Con `primary_exchange` vacío se deja
    que IB elija la bolsa (SMART). `adjusted_only=True` pide solo ADJUSTED_LAST (una petición por valor en lugar
    de una por año): rellena `adj_close` y el volumen, y deja vacíos los precios sin ajustar.
    """

    name = "ibkr"
    volume_scope = "unknown"  # comprueba si el volumen es solo BME o consolidado

    def __init__(
        self,
        host: str,
        port: int,
        client_id: int,
        primary_exchange: str,
        pacing_seconds: float = 11,
        chunk_years: int = 1,
        currency: str = "EUR",
        adjusted_only: bool = False,
    ):
        self.currency = currency
        self.adjusted_only = adjusted_only
        self.host = host
        self.port = port
        self.client_id = client_id
        self.primary_exchange = primary_exchange
        self.pacing_seconds = pacing_seconds
        self.chunk_years = chunk_years
        self.ib: Any = None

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
        if exchange:
            contract = Stock(symbol, "SMART", self.currency, primaryExchange=exchange)
        else:
            contract = Stock(symbol, "SMART", self.currency)
        qualified = [c for c in self.ib.qualifyContracts(contract) if c is not None]
        if not qualified:
            raise LookupError(
                f"IB no reconoce {symbol} en {exchange}. Busca el símbolo correcto con: ibex-data find-symbol <texto>"
            )
        return qualified[0]

    def search_symbols(self, text: str) -> list[dict]:
        """Busca valores en IB por texto (nombre o símbolo). Solo acciones."""
        found = []
        for desc in self.ib.reqMatchingSymbols(text) or []:
            c = desc.contract
            if c.secType != "STK":
                continue
            found.append(
                {
                    "symbol": c.symbol,
                    "primary_exchange": c.primaryExchange,
                    "currency": c.currency,
                    "name": getattr(c, "description", "") or "",
                }
            )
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
                contract,
                endDateTime="",
                durationStr=duration,
                barSizeSetting="1 day",
                whatToShow="ADJUSTED_LAST",
                useRTH=True,
                formatDate=1,
            )
            time.sleep(self.pacing_seconds)
            if bars:
                return bars
        return []

    def fetch_daily(self, symbol: str, start: date, end: date) -> list[dict]:
        contract = self._contract(symbol)
        if self.adjusted_only:
            return self._adjusted_rows(contract, start, end)
        trades: dict[date, Any] = {}
        adjusted: dict[date, Any] = {}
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
            rows.append(
                {
                    "date": d,
                    "open": _price(bar.open),
                    "high": _price(bar.high),
                    "low": _price(bar.low),
                    "close": _price(bar.close),
                    "adj_close": _price(adj.close) if adj is not None else None,
                    "volume": int(bar.volume) if bar.volume is not None and bar.volume >= 0 else None,
                }
            )
        return rows

    def _adjusted_rows(self, contract, start: date, end: date) -> list[dict]:
        rows = {}
        for bar in self._adjusted_bars(contract, start):
            d = _to_date(bar.date)
            if start <= d <= end:
                rows[d] = {
                    "date": d,
                    "open": None,
                    "high": None,
                    "low": None,
                    "close": None,
                    "adj_close": _price(bar.close),
                    "volume": int(bar.volume) if bar.volume is not None and bar.volume >= 0 else None,
                }
        return [rows[d] for d in sorted(rows)]


class IBKRFxSource(IBKRSource):
    """Histórico de divisas (IDEALPRO): diario y horario. Sin volumen; precios MIDPOINT.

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
        bars: dict[date, Any] = {}
        cursor = end
        while cursor >= start:
            for bar in self._fx_bars(contract, cursor):
                d = _to_date(bar.date)
                if start <= d <= end:
                    bars[d] = bar
            cursor -= timedelta(days=360 * self.chunk_years)
        return [
            {"date": d, "open": _price(b.open), "high": _price(b.high), "low": _price(b.low), "close": _price(b.close)}
            for d, b in sorted(bars.items())
        ]

    def fetch_hourly(self, pair: str, start: datetime, end: datetime, chunk_days: int = 30) -> list[dict]:
        """Velas de 1 hora (UTC) entre `start` y `end`, pedidas por tramos de `chunk_days` días.

        Precios MIDPOINT (open, high, low, close) y, de las velas BID_ASK, el spread medio de la hora:
        IB da en BID_ASK la apertura como bid medio y el cierre como ask medio, así que spread = cierre − apertura.
        """
        contract = self._contract(pair)
        mid: dict[datetime, Any] = {}
        spread: dict[datetime, float] = {}
        cursor = end
        while cursor > start:
            for bar in self._hourly_bars(contract, cursor, chunk_days, "MIDPOINT"):
                ts = _utc_hour(bar.date)
                if ts is not None and start <= ts <= end:
                    mid[ts] = bar
            for bar in self._hourly_bars(contract, cursor, chunk_days, "BID_ASK"):
                ts = _utc_hour(bar.date)
                bid, ask = _price(bar.open), _price(bar.close)
                if ts is not None and bid and ask and ask >= bid:
                    spread[ts] = ask - bid
            cursor -= timedelta(days=chunk_days)
        return [
            {
                "ts": ts.strftime("%Y-%m-%dT%H:%M"),
                "open": _price(b.open),
                "high": _price(b.high),
                "low": _price(b.low),
                "close": _price(b.close),
                "spread": spread.get(ts),
            }
            for ts, b in sorted(mid.items())
        ]

    def _hourly_bars(self, contract, end: datetime, chunk_days: int, what: str):
        bars = self.ib.reqHistoricalData(
            contract,
            endDateTime=end.replace(tzinfo=timezone.utc),
            durationStr=f"{chunk_days} D",
            barSizeSetting="1 hour",
            whatToShow=what,
            useRTH=False,
            formatDate=2,  # fechas en UTC
        )
        time.sleep(self.pacing_seconds)
        return bars or []

    def _fx_bars(self, contract, end: date):
        bars = self.ib.reqHistoricalData(
            contract,
            endDateTime=end,
            durationStr=f"{self.chunk_years} Y",
            barSizeSetting="1 day",
            whatToShow="MIDPOINT",
            useRTH=False,
            formatDate=1,
        )
        time.sleep(self.pacing_seconds)
        return bars or []
