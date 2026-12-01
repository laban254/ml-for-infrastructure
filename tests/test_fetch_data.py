import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
fetch_data = importlib.import_module("fetch_data")


def test_requested_dataset_is_the_one_loaded(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert fetch_data.main(["--full", "--dataset", "wine"]) == 0
    import pandas as pd

    frame = pd.read_csv(tmp_path / "data" / "wine.csv")
    assert frame.shape == (178, 14)  # wine, not iris


def test_quick_mode_samples_and_verify_detects_tampering(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert fetch_data.main(["--quick", "--dataset", "digits"]) == 0
    assert len((tmp_path / "data" / "digits.csv").read_text().splitlines()) == 101
    assert fetch_data.main(["--verify"]) == 0
    with open(tmp_path / "data" / "digits.csv", "a") as f:
        f.write("tampered\n")
    assert fetch_data.main(["--verify"]) == 1
