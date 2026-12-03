from datetime import date, datetime

from trading_core import db
from trading_core.sources import get_text, to_date


def test_iso_and_clean():
    assert db.iso_date(date(2026, 1, 2)) == "2026-01-02"
    assert db.iso_date(datetime(2026, 1, 2, 15, 0)) == "2026-01-02"
    assert db.clean("  x ") == "x" and db.clean("  ") is None and db.clean(None) is None


def test_connect_rows_by_name(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    conn.execute("CREATE TABLE t (a INTEGER)")
    conn.execute("INSERT INTO t VALUES (7)")
    assert conn.execute("SELECT a FROM t").fetchone()["a"] == 7
    conn.close()


def test_to_date_formats():
    assert to_date("20260102") == date(2026, 1, 2) == to_date("2026-01-02 10:00")


def test_get_text_reads_local_file_url(tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("hola", encoding="utf-8")
    assert get_text(f.as_uri()) == "hola"
