-- Esquema de la base de datos SQLite de sp500-data.
CREATE TABLE IF NOT EXISTS instruments (
    id        INTEGER PRIMARY KEY,
    ticker    TEXT NOT NULL UNIQUE,   -- como en la fuente de la composición (p. ej. BRK.B)
    ib_symbol TEXT NOT NULL,          -- como lo espera IB (p. ej. "BRK B"); admite "SIMB@BOLSA"
    name      TEXT
);

-- Composición del índice en el tiempo: evita el sesgo de supervivencia (un valor solo cuenta mientras estuvo).
CREATE TABLE IF NOT EXISTS index_membership (
    index_name    TEXT NOT NULL,
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    start_date    TEXT NOT NULL,
    end_date      TEXT,                 -- NULL: sigue en el índice
    source        TEXT,
    PRIMARY KEY (index_name, instrument_id, start_date)
);

-- Precios diarios. Con la descarga solo ajustada de IB, open/high/low/close quedan vacíos y adj_close tiene el
-- cierre ajustado por dividendos y splits (el último coincide con el cierre real).
CREATE TABLE IF NOT EXISTS prices_daily (
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    date          TEXT NOT NULL,
    open          REAL,
    high          REAL,
    low           REAL,
    close         REAL,
    adj_close     REAL,
    volume        INTEGER,
    source        TEXT NOT NULL,
    fetched_at    TEXT NOT NULL,
    PRIMARY KEY (instrument_id, date, source)
);

CREATE TABLE IF NOT EXISTS benchmark_daily (
    symbol     TEXT NOT NULL,
    date       TEXT NOT NULL,
    adj_close  REAL,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (symbol, date, source)
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id          INTEGER PRIMARY KEY,
    item        TEXT NOT NULL,
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    rows        INTEGER NOT NULL,
    status      TEXT NOT NULL,
    message     TEXT
);
