"""Conexión, creación del esquema y utilidades comunes del almacén SQLite."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from importlib import resources
from typing import Optional

SCHEMA = resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _iso(d) -> str:
    if isinstance(d, datetime):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    return str(d)


def _clean(value: Optional[str]) -> Optional[str]:
    value = (value or "").strip()
    return value or None


def connect(path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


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
