"""EXTRA-WARNING-01: the full deterministic acceptance run (tools/warning_study.py) must pass
every scenario x mode check and write an event log with no participant-identifying columns."""
import csv

from tools.warning_study import run_all, write_csv

BANNED_COLUMNS = {"name", "phone", "email", "participant", "student_id", "user_id"}


def test_every_scenario_times_mode_combination_passes_its_acceptance_check():
    _, report = run_all()
    assert len(report) == 15
    assert all(r["pass"] for r in report)


def test_event_log_has_no_participant_identifying_columns(tmp_path):
    rows, _ = run_all()
    csv_path = tmp_path / "warning_study.csv"
    write_csv(rows, csv_path)
    with csv_path.open(encoding="utf-8") as handle:
        header = set(next(csv.reader(handle)))
    assert not header & BANNED_COLUMNS
    assert {"attempt_code", "scenario", "mode", "level", "violation"} <= header
