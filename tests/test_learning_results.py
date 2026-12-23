"""The standalone learning_results CLI tool: recording and summarizing pre/post scores."""
import pytest

from tools.learning_results import read_records, record, summarize, EXAMPLE_ROWS


def test_record_appends_and_read_records_round_trips(tmp_path):
    path = tmp_path / "learning_results.csv"
    record(path, "p1", "pre", 2, 6)
    record(path, "p1", "post", 5, 6)
    rows = read_records(path)
    assert rows == [{"user": "P1", "phase": "pre", "score": 2, "total": 6},
                    {"user": "P1", "phase": "post", "score": 5, "total": 6}]


def test_record_rejects_bad_phase_or_score(tmp_path):
    path = tmp_path / "learning_results.csv"
    with pytest.raises(ValueError):
        record(path, "p1", "midterm", 1, 6)
    with pytest.raises(ValueError):
        record(path, "p1", "pre", 7, 6)


def test_summarize_separates_complete_participants_from_incomplete():
    rows = [{"user": "P1", "phase": "pre", "score": 2, "total": 6}, {"user": "P1", "phase": "post", "score": 5, "total": 6},
            {"user": "P2", "phase": "pre", "score": 3, "total": 6}]  # P2 never took the post-test
    result = summarize(rows)
    assert result["n"] == 1 and result["incomplete"] == ["P2"]
    assert result["per_user"]["P1"]["gain"] == 3
    assert result["mean_gain"] == 3


def test_summarize_rejects_mismatched_totals_between_phases():
    rows = [{"user": "P1", "phase": "pre", "score": 2, "total": 6}, {"user": "P1", "phase": "post", "score": 5, "total": 8}]
    with pytest.raises(ValueError, match="total differs"):
        summarize(rows)


def test_example_rows_are_labelled_synthetic():
    result = summarize(EXAMPLE_ROWS)
    assert result["n"] == 2 and result["mean_gain"] is not None
