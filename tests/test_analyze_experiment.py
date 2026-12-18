"""Phase IV P4-10: ANOVA over tools/experiment_timing.py's output. See that script's module
docstring: the underlying numbers are synthetic, not a real human study."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from analyze_experiment import load  # noqa: E402


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["user", "trial", "condition", "seconds"])
        writer.writeheader()
        writer.writerows(rows)


def test_load_groups_seconds_by_condition(tmp_path):
    path = tmp_path / "timing.csv"
    write_csv(path, [
        {"user": "u1", "trial": 1, "condition": "object", "seconds": "0.20"},
        {"user": "u1", "trial": 1, "condition": "mediapipe", "seconds": "0.40"},
        {"user": "u2", "trial": 1, "condition": "object", "seconds": "0.22"},
    ])
    by_condition = load(path)
    assert by_condition == {"object": [0.20, 0.22], "mediapipe": [0.40]}


def test_anova_detects_a_clear_difference_between_conditions(tmp_path):
    from scipy.stats import f_oneway
    path = tmp_path / "timing.csv"
    rows = [{"user": f"u{i}", "trial": 1, "condition": "object", "seconds": f"{0.18 + i * 0.001}"} for i in range(10)]
    rows += [{"user": f"u{i}", "trial": 1, "condition": "mediapipe", "seconds": f"{0.40 + i * 0.001}"} for i in range(10)]
    write_csv(path, rows)
    by_condition = load(path)
    statistic, p_value = f_oneway(*by_condition.values())
    assert p_value < 0.05
