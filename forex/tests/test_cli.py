from forex_data import config
from forex_data.cli import main


def test_basic_flow(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "data" / "fx.db")
    cur = tmp_path / "c.csv"
    cur.write_text("code,name,rate_series,cpi_series\nUSD,Dólar,R,\nEUR,Euro,R2,\n", encoding="utf-8")
    pairs = tmp_path / "p.csv"
    pairs.write_text("pair,base,quote,cost_bp\nEURUSD,EUR,USD,1\n", encoding="utf-8")
    csv = tmp_path / "eurusd.csv"
    csv.write_text(
        "date,open,high,low,close\n2026-01-02,1.1,1.1,1.1,1.1\n2026-01-05,1.2,1.2,1.2,1.2\n", encoding="utf-8"
    )
    assert main(["init-db"]) == 0
    assert main(["load-reference", "--currencies", str(cur), "--pairs", str(pairs)]) == 0
    assert main(["import-fx-csv", "--pair", "EURUSD", "--file", str(csv)]) == 0
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "EURUSD" in out and "RATE_USD" in out
    assert main(["positions", "--strategy", "Media 200"]) == 0
