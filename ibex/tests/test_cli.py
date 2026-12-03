from ibex_data import config
from ibex_data.cli import main


def test_basic_flow_runs_in_empty_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "data" / "market_data.db")
    csv = tmp_path / "u.csv"
    csv.write_text("ticker,ib_symbol,name,isin,exchange,currency\nSAN,SAN,Santander,,BME,EUR\n")
    assert main(["init-db"]) == 0
    assert main(["load-universe", "--csv", str(csv)]) == 0
    assert main(["status"]) == 0
    assert "Acciones en el universo" in capsys.readouterr().out
