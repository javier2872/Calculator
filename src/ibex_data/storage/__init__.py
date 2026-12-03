"""Almacén SQLite de datos de mercado.

Fachada: reúne en `ibex_data.storage` las funciones de los submódulos para que el resto del código
siga usando `storage.<función>`.
"""

from .db import SCHEMA, _clean, _iso, connect, init_db, utc_now
from .fx import last_fx_date, load_fx_pairs_csv, log_fx_fetch, upsert_fx, upsert_fx_pair
from .issues import ISSUE_STATUSES, issue_counts, load_reviews_csv, open_issues, review_issue
from .macro import load_cb_meetings_csv, load_macro_series_csv, next_meetings, upsert_macro_obs, upsert_macro_series
from .prices import last_date, load_universe_csv, log_fetch, set_membership, upsert_instrument, upsert_prices

__all__ = [
    "SCHEMA",
    "ISSUE_STATUSES",
    "connect",
    "init_db",
    "utc_now",
    "_clean",
    "_iso",
    "upsert_instrument",
    "set_membership",
    "upsert_prices",
    "last_date",
    "log_fetch",
    "load_universe_csv",
    "upsert_fx_pair",
    "load_fx_pairs_csv",
    "upsert_fx",
    "last_fx_date",
    "log_fx_fetch",
    "upsert_macro_series",
    "load_macro_series_csv",
    "upsert_macro_obs",
    "load_cb_meetings_csv",
    "next_meetings",
    "review_issue",
    "load_reviews_csv",
    "open_issues",
    "issue_counts",
]
