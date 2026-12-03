"""Conexión, creación del esquema y utilidades comunes del almacén SQLite."""

from __future__ import annotations

import sqlite3
from importlib import resources

from trading_core.db import clean as _clean
from trading_core.db import connect, utc_now
from trading_core.db import iso_date as _iso

__all__ = ["SCHEMA", "_clean", "_iso", "connect", "init_db", "utc_now"]

SCHEMA = resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")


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
