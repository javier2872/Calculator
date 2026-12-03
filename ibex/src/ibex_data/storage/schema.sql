-- Esquema de la base de datos SQLite de ibex-data.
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
