"""One-way ANOVA over tools/experiment_timing.py's per-condition completion times.

SYNTHETIC DATA WARNING (AGENTS.md: "Synthetic sensor events are not live camera or BLE
evidence"): tools/experiment_timing.py drives backend.engine.Engine directly with an
artificial per-step delay standing in for human interaction time. It does not measure real
users. The ANOVA below is therefore a worked statistical method on placeholder numbers, not
a finding about which condition is actually faster for a real learner. Replace
data/timing_experiment.csv with a real 5-participant study's output (same three columns:
user, trial, condition, seconds) and rerun this script before citing the result as evidence.

Usage: .venv/Scripts/python.exe tools/analyze_experiment.py [--csv data/timing_experiment.csv]
"""
import argparse
import csv
import statistics
import sys
from pathlib import Path

from scipy.stats import f_oneway

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path) -> dict[str, list[float]]:
    by_condition: dict[str, list[float]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            by_condition.setdefault(row["condition"], []).append(float(row["seconds"]))
    return by_condition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default=str(ROOT / "data" / "timing_experiment.csv"))
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args()
    path = Path(args.csv)
    if not path.exists():
        sys.exit(f"{path} does not exist. Run tools/experiment_timing.py first (or point --csv at a real study's export).")
    by_condition = load(path)
    if len(by_condition) < 2:
        sys.exit("Need at least two conditions in the CSV to run an ANOVA.")
    print("SYNTHETIC DATA -- see this script's module docstring before citing any of this.\n")
    print(f"Source: {path}")
    for condition, values in sorted(by_condition.items()):
        print(f"  {condition}: n={len(values)}  mean={statistics.mean(values):.3f}s  "
              f"stdev={statistics.stdev(values) if len(values) > 1 else 0:.3f}s")
    statistic, p_value = f_oneway(*by_condition.values())
    print(f"\nOne-way ANOVA across {len(by_condition)} condition(s): F={statistic:.4f}  p={p_value:.4f}")
    if p_value < args.alpha:
        print(f"p < {args.alpha}: reject the null hypothesis that all condition means are equal "
              "(on this synthetic data only -- see the warning above).")
    else:
        print(f"p >= {args.alpha}: no significant difference detected between condition means "
              "(on this synthetic data only -- see the warning above).")


if __name__ == "__main__":
    main()
