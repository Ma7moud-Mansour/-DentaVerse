"""Phase IV P4-09: the real-user study logger (tools/run_user_study.py). Only the file-header
setup is unit-testable; the interactive timing loop is exercised by a human facilitator per
docs/user-study-protocol.md, not by automated tests."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_user_study  # noqa: E402


def test_ensure_header_creates_the_expected_csv_columns(tmp_path, monkeypatch):
    out = tmp_path / "user_study.csv"
    monkeypatch.setattr(run_user_study, "OUT", out)
    run_user_study.ensure_header()
    with out.open(newline="", encoding="utf-8") as handle:
        header = next(csv.reader(handle))
    assert header == ["user", "trial", "condition", "seconds"]


def test_ensure_header_does_not_overwrite_existing_rows(tmp_path, monkeypatch):
    out = tmp_path / "user_study.csv"
    out.write_text("user,trial,condition,seconds\nP1,1,object,12.3\n", encoding="utf-8")
    monkeypatch.setattr(run_user_study, "OUT", out)
    run_user_study.ensure_header()
    assert "P1" in out.read_text(encoding="utf-8")
