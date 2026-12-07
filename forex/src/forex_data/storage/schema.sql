-- Esquema de la base de datos SQLite de forex-data.
CREATE TABLE IF NOT EXISTS currencies (
    code TEXT PRIMARY KEY,
    name TEXT
);

CREATE TABLE IF NOT EXISTS fx_pairs (
    id      INTEGER PRIMARY KEY,
    pair    TEXT NOT NULL UNIQUE,      -- p. ej. EURUSD: precio de 1 EUR en USD
    base    TEXT NOT NULL,
    quote   TEXT NOT NULL,
    cost_bp REAL                       -- coste estimado por lado (horquilla/2 + comisión), en puntos básicos
);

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

-- Velas de 1 hora (hora de inicio en UTC, 'AAAA-MM-DDTHH:MM'). Precios MIDPOINT; spread = ask medio − bid medio
-- de la hora (velas BID_ASK de IB). Tabla separada de fx_daily: el análisis diario no cambia.
CREATE TABLE IF NOT EXISTS fx_hourly (
    pair_id    INTEGER NOT NULL REFERENCES fx_pairs(id),
    ts         TEXT NOT NULL,
    open       REAL,
    high       REAL,
    low        REAL,
    close      REAL,
    spread     REAL,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (pair_id, ts, source)
);

-- Tipos de interés (kind = 'rate', % anual) e inflación (kind = 'cpi', índice) de cada moneda.
CREATE TABLE IF NOT EXISTS macro_series (
    id          INTEGER PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,  -- RATE_USD, CPI_EUR...
    currency    TEXT,
    kind        TEXT NOT NULL,
    provider    TEXT,
    provider_id TEXT
);

CREATE TABLE IF NOT EXISTS macro_observations (
    series_id  INTEGER NOT NULL REFERENCES macro_series(id),
    date       TEXT NOT NULL,          -- inicio del periodo (mes o trimestre) en FRED
    value      REAL NOT NULL,
    source     TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (series_id, date, source)
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id          INTEGER PRIMARY KEY,
    item        TEXT NOT NULL,
    source      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    rows        INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL,
    message     TEXT
);
