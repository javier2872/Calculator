"""Almacén SQLite de datos de mercado."""
from __future__ import annotations

import csv
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS instruments (
    id         INTEGER PRIMARY KEY,
    ticker     TEXT NOT NULL UNIQUE,
    ib_symbol  TEXT,
    isin       TEXT,
    name       TEXT,
    exchange   TEXT NOT NULL DEFAULT 'BME',
    currency   TEXT NOT NULL DEFAULT 'EUR'
);

-- Composición del índice en el tiempo (evita el sesgo de supervivencia).
CREATE TABLE IF NOT EXISTS index_membership (
    index_name    TEXT NOT NULL,
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    start_date    TEXT NOT NULL,
    end_date      TEXT,
    source        TEXT,
    PRIMARY KEY (index_name, instrument_id, start_date)
);

-- open/high/low/close SIN ajustar; adj_close ajustado por dividendos y splits.
CREATE TABLE IF NOT EXISTS prices_daily (
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date          TEXT NOT NULL,
    open          REAL,
    high          REAL,
    low           REAL,
    close         REAL,
    adj_close     REAL,
    volume        INTEGER,
    volume_scope  TEXT NOT NULL DEFAULT 'unknown',  -- primary | consolidated | unknown
    source        TEXT NOT NULL,
    fetched_at    TEXT NOT NULL,
    PRIMARY KEY (instrument_id, date, source)
);

-- Divisas: cotización de 1 unidad de `base` en `quote` (p. ej. EURUSD = dólares por euro).
CREATE TABLE IF NOT EXISTS fx_pairs (
    id        INTEGER PRIMARY KEY,
    pair      TEXT NOT NULL UNIQUE,
    base      TEXT NOT NULL,
    quote     TEXT NOT NULL,
    ib_symbol TEXT
);

-- Las divisas no tienen volumen consolidado; los precios son punto medio (MIDPOINT).
CREATE TABLE IF NOT EXISTS fx_daily (
    pair_id    INTEGER NOT NULL REFERENCES fx_pairs(id),
    date       TEXT NOT NULL,
    open       REAL,
    high       REAL,
    low        REAL,
    close      REAL,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (pair_id, date, source)
);

CREATE TABLE IF NOT EXISTS fx_fetch_log (
    id          INTEGER PRIMARY KEY,
    pair_id     INTEGER REFERENCES fx_pairs(id),
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    rows        INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL,
    message     TEXT
);

CREATE TABLE IF NOT EXISTS fx_quality_issues (
    id          INTEGER PRIMARY KEY,
    pair_id     INTEGER NOT NULL REFERENCES fx_pairs(id),
    date        TEXT NOT NULL,
    check_name  TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT '',
    detail      TEXT,
    detected_at TEXT NOT NULL,
    UNIQUE (pair_id, date, check_name, source)
);

-- Macro: tipos oficiales y otras series por país/divisa.
CREATE TABLE IF NOT EXISTS macro_series (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,   -- p. ej. ECB_DFR, FED_FUNDS
    name        TEXT,
    currency    TEXT,
    frequency   TEXT,                   -- daily | monthly ...
    provider    TEXT,                   -- fred | csv
    provider_id TEXT                    -- id en el proveedor (p. ej. ECBDFR en FRED)
);

CREATE TABLE IF NOT EXISTS macro_observations (
    series_id  INTEGER NOT NULL REFERENCES macro_series(id),
    date       TEXT NOT NULL,
    value      REAL NOT NULL,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (series_id, date, source)
);

-- Calendario de reuniones de bancos centrales (fechas oficiales, importadas de CSV).
CREATE TABLE IF NOT EXISTS cb_meetings (
    bank         TEXT NOT NULL,         -- ECB, FED, BOE, BOJ, PBOC
    meeting_date TEXT NOT NULL,
    source       TEXT NOT NULL DEFAULT 'csv',
    PRIMARY KEY (bank, meeting_date)
);

-- Serie consolidada: una fila por instrumento y fecha, construida con `ibex-data build-best`
-- a partir de prices_daily (IB como base; Yahoo solo rellena huecos y corrige ajustes conocidos).
CREATE TABLE IF NOT EXISTS prices_best (
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date          TEXT NOT NULL,
    open          REAL,
    high          REAL,
    low           REAL,
    close         REAL,
    adj_close     REAL,
    volume        INTEGER,
    price_source  TEXT NOT NULL,   -- fuente de open/high/low/close/volume
    adj_source    TEXT,            -- fuente de adj_close
    note          TEXT,
    built_at      TEXT NOT NULL,
    PRIMARY KEY (instrument_id, date)
);

-- Indicadores calculados día a día (causales: el valor de un día solo usa datos hasta ese día).
CREATE TABLE IF NOT EXISTS indicators_daily (
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date          TEXT NOT NULL,
    params_key    TEXT NOT NULL,
    macd          REAL,
    macd_signal   REAL,
    macd_hist     REAL,
    rsi           REAL,
    PRIMARY KEY (instrument_id, date, params_key)
);

-- Señales de las estrategias (solo buy/sell). `features` es un JSON con los indicadores y el contexto.
CREATE TABLE IF NOT EXISTS signals (
    id            INTEGER PRIMARY KEY,
    strategy      TEXT NOT NULL,
    version       TEXT NOT NULL,
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date          TEXT NOT NULL,
    signal        TEXT NOT NULL,         -- buy | sell
    price_adj     REAL,                  -- cierre ajustado del día de la señal
    features      TEXT,
    created_at    TEXT NOT NULL,
    UNIQUE (strategy, version, instrument_id, date)
);

-- Qué hizo el precio tras cada señal. Rentabilidades brutas (sin costes).
CREATE TABLE IF NOT EXISTS signal_outcomes (
    signal_id   INTEGER PRIMARY KEY REFERENCES signals(id) ON DELETE CASCADE,
    entry_date  TEXT,
    entry_price REAL,                    -- apertura de la sesión siguiente, en escala ajustada
    ret_5       REAL,
    ret_20      REAL,
    ret_60      REAL
);

-- Operaciones simuladas (largo solo): entrada y salida en la apertura de la sesión siguiente a la señal.
CREATE TABLE IF NOT EXISTS trades (
    id            INTEGER PRIMARY KEY,
    strategy      TEXT NOT NULL,
    version       TEXT NOT NULL,
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    entry_date    TEXT NOT NULL,
    entry_price   REAL NOT NULL,
    exit_date     TEXT NOT NULL,
    exit_price    REAL NOT NULL,
    gross_ret     REAL NOT NULL,
    net_ret       REAL NOT NULL,         -- tras costes en entrada y salida
    holding_days  INTEGER NOT NULL,      -- sesiones
    status        TEXT NOT NULL          -- closed | open (valorada al último cierre)
);

-- Estrategia B (y futuras de cartera): selección de cada fin de mes, antes del control de volatilidad.
CREATE TABLE IF NOT EXISTS portfolio_targets (
    strategy      TEXT NOT NULL,
    version       TEXT NOT NULL,
    date          TEXT NOT NULL,         -- fecha de decisión (último día del mes)
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    weight        REAL NOT NULL,         -- peso objetivo antes del control de volatilidad
    score         REAL,                  -- momentum 12-1
    rank          INTEGER,
    filter_on     INTEGER NOT NULL,      -- 1 = el filtro del Ibex permite invertir; 0 = liquidez ese mes
    created_at    TEXT NOT NULL,
    PRIMARY KEY (strategy, version, date, instrument_id)
);

-- Estrategia B: resultado diario de la cartera simulada (costes incluidos).
CREATE TABLE IF NOT EXISTS portfolio_daily (
    strategy   TEXT NOT NULL,
    version    TEXT NOT NULL,
    date       TEXT NOT NULL,
    filter_on  INTEGER NOT NULL,
    vol_scale  REAL NOT NULL,           -- fracción invertida que permite el control de volatilidad
    exposure   REAL NOT NULL,           -- inversión efectiva ese día
    ret_net    REAL NOT NULL,           -- rentabilidad neta del día
    nav        REAL NOT NULL,           -- valor acumulado (empieza en 1)
    PRIMARY KEY (strategy, version, date)
);

CREATE TABLE IF NOT EXISTS benchmark_daily (
    symbol    TEXT NOT NULL,
    date      TEXT NOT NULL,
    close     REAL,
    adj_close REAL,
    source    TEXT NOT NULL,
    PRIMARY KEY (symbol, date, source)
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id            INTEGER PRIMARY KEY,
    instrument_id INTEGER REFERENCES instruments(id),
    source        TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    finished_at   TEXT NOT NULL,
    rows          INTEGER NOT NULL DEFAULT 0,
    status        TEXT NOT NULL,
    message       TEXT
);

CREATE TABLE IF NOT EXISTS quality_issues (
    id            INTEGER PRIMARY KEY,
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date          TEXT NOT NULL,
    check_name    TEXT NOT NULL,
    source        TEXT NOT NULL DEFAULT '',
    detail        TEXT,
    detected_at   TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'open',  -- open | real_event | data_defect | ignored
    note          TEXT,
    reviewed_at   TEXT,
    UNIQUE (instrument_id, date, check_name, source)
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _iso(d) -> str:
    if isinstance(d, datetime):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    return str(d)


def connect(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


ISSUE_STATUSES = ("open", "real_event", "data_defect", "ignored")


def _migrate(conn: sqlite3.Connection) -> None:
    """Añade a bases de datos antiguas las columnas de revisión de incidencias."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(quality_issues)")}
    if "status" not in cols:
        conn.execute("ALTER TABLE quality_issues ADD COLUMN status TEXT NOT NULL DEFAULT 'open'")
    if "note" not in cols:
        conn.execute("ALTER TABLE quality_issues ADD COLUMN note TEXT")
    if "reviewed_at" not in cols:
        conn.execute("ALTER TABLE quality_issues ADD COLUMN reviewed_at TEXT")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()


def upsert_instrument(
    conn: sqlite3.Connection,
    ticker: str,
    ib_symbol: Optional[str] = None,
    isin: Optional[str] = None,
    name: Optional[str] = None,
    exchange: str = "BME",
    currency: str = "EUR",
) -> int:
    conn.execute(
        """
        INSERT INTO instruments (ticker, ib_symbol, isin, name, exchange, currency)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(ticker) DO UPDATE SET
            ib_symbol = excluded.ib_symbol,
            isin      = COALESCE(excluded.isin, instruments.isin),
            name      = COALESCE(excluded.name, instruments.name),
            exchange  = excluded.exchange,
            currency  = excluded.currency
        """,
        (ticker, ib_symbol, isin, name, exchange, currency),
    )
    conn.commit()
    return conn.execute("SELECT id FROM instruments WHERE ticker = ?", (ticker,)).fetchone()["id"]


def set_membership(conn, index_name: str, instrument_id: int, start_date: str,
                   end_date: Optional[str] = None, source: str = "manual") -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO index_membership
            (index_name, instrument_id, start_date, end_date, source)
        VALUES (?, ?, ?, ?, ?)
        """,
        (index_name, instrument_id, start_date, end_date, source),
    )
    conn.commit()


def upsert_prices(conn, instrument_id: int, rows: Iterable[dict], source: str,
                  volume_scope: str = "unknown") -> int:
    now = utc_now()
    data = [
        (
            instrument_id, _iso(r["date"]), r.get("open"), r.get("high"), r.get("low"),
            r.get("close"), r.get("adj_close"), r.get("volume"), volume_scope, source, now,
        )
        for r in rows
    ]
    conn.executemany(
        """
        INSERT INTO prices_daily
            (instrument_id, date, open, high, low, close, adj_close, volume,
             volume_scope, source, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(instrument_id, date, source) DO UPDATE SET
            open = excluded.open, high = excluded.high, low = excluded.low,
            close = excluded.close, adj_close = excluded.adj_close,
            volume = excluded.volume, volume_scope = excluded.volume_scope,
            fetched_at = excluded.fetched_at
        """,
        data,
    )
    conn.commit()
    return len(data)


def last_date(conn, instrument_id: int, source: str) -> Optional[str]:
    row = conn.execute(
        "SELECT MAX(date) AS d FROM prices_daily WHERE instrument_id = ? AND source = ?",
        (instrument_id, source),
    ).fetchone()
    return row["d"]


def log_fetch(conn, instrument_id: Optional[int], source: str, started_at: str,
              rows: int, status: str, message: str = "") -> None:
    conn.execute(
        """
        INSERT INTO fetch_log
            (instrument_id, source, started_at, finished_at, rows, status, message)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (instrument_id, source, started_at, utc_now(), rows, status, message),
    )
    conn.commit()


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def load_universe_csv(conn, csv_path, index_name: str = "IBEX35",
                      as_of: Optional[str] = None) -> int:
    """Carga el universo desde CSV. La composición histórica se importa aparte."""
    as_of = as_of or date.today().isoformat()
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ticker = _clean(row.get("ticker"))
            if not ticker:
                continue
            inst_id = upsert_instrument(
                conn,
                ticker=ticker,
                ib_symbol=_clean(row.get("ib_symbol")) or ticker,
                isin=_clean(row.get("isin")),
                name=_clean(row.get("name")),
                exchange=_clean(row.get("exchange")) or "BME",
                currency=_clean(row.get("currency")) or "EUR",
            )
            set_membership(conn, index_name, inst_id, as_of)
            count += 1
    return count


# ---------------------------------------------------------------- divisas
def upsert_fx_pair(conn, pair: str, base: str, quote: str, ib_symbol: Optional[str] = None) -> int:
    conn.execute(
        """
        INSERT INTO fx_pairs (pair, base, quote, ib_symbol) VALUES (?, ?, ?, ?)
        ON CONFLICT(pair) DO UPDATE SET base = excluded.base, quote = excluded.quote,
                                        ib_symbol = excluded.ib_symbol
        """,
        (pair, base, quote, ib_symbol),
    )
    conn.commit()
    return conn.execute("SELECT id FROM fx_pairs WHERE pair = ?", (pair,)).fetchone()["id"]


def load_fx_pairs_csv(conn, csv_path) -> int:
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            pair = _clean(row.get("pair"))
            if not pair:
                continue
            upsert_fx_pair(conn, pair, _clean(row.get("base")) or pair[:3],
                           _clean(row.get("quote")) or pair[3:], _clean(row.get("ib_symbol")))
            count += 1
    return count


def upsert_fx(conn, pair_id: int, rows: Iterable[dict], source: str) -> int:
    now = utc_now()
    data = [(pair_id, _iso(r["date"]), r.get("open"), r.get("high"), r.get("low"),
             r.get("close"), source, now) for r in rows]
    conn.executemany(
        """
        INSERT INTO fx_daily (pair_id, date, open, high, low, close, source, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(pair_id, date, source) DO UPDATE SET
            open = excluded.open, high = excluded.high, low = excluded.low,
            close = excluded.close, fetched_at = excluded.fetched_at
        """,
        data,
    )
    conn.commit()
    return len(data)


def last_fx_date(conn, pair_id: int, source: str) -> Optional[str]:
    return conn.execute("SELECT MAX(date) AS d FROM fx_daily WHERE pair_id = ? AND source = ?",
                        (pair_id, source)).fetchone()["d"]


def log_fx_fetch(conn, pair_id: Optional[int], source: str, started_at: str,
                 rows: int, status: str, message: str = "") -> None:
    conn.execute(
        """INSERT INTO fx_fetch_log (pair_id, source, started_at, finished_at, rows, status, message)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (pair_id, source, started_at, utc_now(), rows, status, message),
    )
    conn.commit()


# ---------------------------------------------------------------- macro
def upsert_macro_series(conn, code: str, name=None, currency=None, frequency=None,
                        provider=None, provider_id=None) -> int:
    conn.execute(
        """
        INSERT INTO macro_series (code, name, currency, frequency, provider, provider_id)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET
            name = COALESCE(excluded.name, macro_series.name),
            currency = COALESCE(excluded.currency, macro_series.currency),
            frequency = COALESCE(excluded.frequency, macro_series.frequency),
            provider = COALESCE(excluded.provider, macro_series.provider),
            provider_id = COALESCE(excluded.provider_id, macro_series.provider_id)
        """,
        (code, name, currency, frequency, provider, provider_id),
    )
    conn.commit()
    return conn.execute("SELECT id FROM macro_series WHERE code = ?", (code,)).fetchone()["id"]


def load_macro_series_csv(conn, csv_path) -> int:
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = _clean(row.get("code"))
            if code:
                upsert_macro_series(conn, code, _clean(row.get("name")), _clean(row.get("currency")),
                                    _clean(row.get("frequency")), _clean(row.get("provider")),
                                    _clean(row.get("provider_id")))
                count += 1
    return count


def upsert_macro_obs(conn, series_id: int, rows: Iterable[tuple], source: str) -> int:
    """rows: (fecha, valor). Se ignoran los valores nulos."""
    now = utc_now()
    data = [(series_id, _iso(d), float(v), source, now) for d, v in rows if v is not None]
    conn.executemany(
        """
        INSERT INTO macro_observations (series_id, date, value, source, fetched_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(series_id, date, source) DO UPDATE SET
            value = excluded.value, fetched_at = excluded.fetched_at
        """,
        data,
    )
    conn.commit()
    return len(data)


def load_cb_meetings_csv(conn, csv_path, source: str = "csv") -> int:
    """CSV con columnas: bank, meeting_date. Las fechas deben venir de la web oficial del banco."""
    count = 0
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            bank, d = _clean(row.get("bank")), _clean(row.get("meeting_date"))
            if bank and d:
                conn.execute("INSERT OR IGNORE INTO cb_meetings (bank, meeting_date, source) "
                             "VALUES (?, ?, ?)", (bank.upper(), d, source))
                count += 1
    conn.commit()
    return count


def next_meetings(conn, as_of: str):
    """Próxima reunión de cada banco a partir de `as_of` (inclusive)."""
    return conn.execute(
        "SELECT bank, MIN(meeting_date) AS meeting_date FROM cb_meetings "
        "WHERE meeting_date >= ? GROUP BY bank ORDER BY meeting_date", (as_of,)).fetchall()


# ------------------------------------------------- revisión de incidencias
def review_issue(conn, ticker: str, date_: str, status: str, note: Optional[str] = None,
                 check: Optional[str] = None) -> int:
    """Marca como revisadas las incidencias de `ticker` en `date_` (opcionalmente solo `check`).

    Devuelve cuántas filas ha cambiado.
    """
    if status not in ISSUE_STATUSES:
        raise ValueError(f"Estado no válido: {status!r}. Usa uno de {ISSUE_STATUSES}")
    cur = conn.execute(
        """
        UPDATE quality_issues SET status = ?, note = ?, reviewed_at = ?
        WHERE date = ? AND (? IS NULL OR check_name = ?)
          AND instrument_id = (SELECT id FROM instruments WHERE ticker = ?)
        """,
        (status, note, utc_now() if status != "open" else None, date_, check, check, ticker),
    )
    conn.commit()
    return cur.rowcount


def load_reviews_csv(conn, csv_path) -> tuple[int, list[str]]:
    """CSV: ticker,date,check,status,note. Devuelve (aplicadas, líneas sin incidencia asociada)."""
    applied, missing = 0, []
    with open(Path(csv_path), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ticker, d = _clean(row.get("ticker")), _clean(row.get("date"))
            if not ticker or not d:
                continue
            n = review_issue(conn, ticker, d, _clean(row.get("status")) or "open",
                             _clean(row.get("note")), _clean(row.get("check")))
            if n:
                applied += n
            else:
                missing.append(f"{ticker} {d} {_clean(row.get('check')) or ''}".strip())
    return applied, missing


def open_issues(conn):
    return conn.execute(
        """
        SELECT i.ticker, q.date, q.check_name, q.detail, q.source
        FROM quality_issues q JOIN instruments i ON i.id = q.instrument_id
        WHERE q.status = 'open' ORDER BY i.ticker, q.date
        """).fetchall()


def issue_counts(conn) -> dict:
    return {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) AS n FROM quality_issues GROUP BY status")}
