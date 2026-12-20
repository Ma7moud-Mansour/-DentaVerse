"""EXTRA-WARNING-01: deterministic acceptance-test runner for the warning-rule system.

Runs the team brief's five synthetic scenarios (approach, retreat, parallel pass, tool switch,
jitter near the boundary) against each of the three comparison modes (off/distance/predictive)
using the unmodified backend.warnings_engine.WarningTracker, and writes an attempt-level CSV
event log with no participant-identifying fields. This is a code-level acceptance study, not a
human-subjects result -- see AGENTS.md's distinction between synthetic sensor events and live
evidence; a real learner's timing/performance claim needs its own separate, consented study
(tools/run_user_study.py).

Usage: .venv/Scripts/python.exe tools/warning_study.py [--csv data/warning_study.csv]
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.warnings_engine import DANGER_ZONE, MODES, WarningTracker  # noqa: E402

CENTER = DANGER_ZONE["center"]
RADIUS = DANGER_ZONE["radius"]
DT = 0.05


def _outward(distance: float) -> tuple:
    return (CENTER[0], CENTER[1] - RADIUS - distance, CENTER[2])


def approach() -> list[tuple]:
    return [_outward(d) for d in (0.6, 0.4, 0.25, 0.12, 0.02, -0.01)]


def retreat() -> list[tuple]:
    return [_outward(d) for d in (0.01, 0.1, 0.25, 0.4, 0.6)]


def parallel_pass() -> list[tuple]:
    return [(CENTER[0] + 0.5, CENTER[1] + x * 0.02, CENTER[2]) for x in range(8)]


def tool_switch() -> list[tuple]:
    """Fast approach, then a mid-attempt tool change (the gap the caller resets history on)."""
    return approach()[:3]


def jitter() -> list[tuple]:
    return [_outward(d) for d in (0.01, -0.005, 0.015, -0.002, 0.012, -0.004, 0.008)]


SCENARIOS = {
    "approach": (approach, False),
    "retreat": (retreat, False),
    "parallel_pass": (parallel_pass, False),
    "tool_switch": (tool_switch, True),
    "jitter": (jitter, False),
}
EXPECTED_VIOLATION = {"approach": True, "retreat": False, "parallel_pass": False, "tool_switch": False, "jitter": True}


def run_attempt(scenario: str, mode: str, task: str, attempt_code: str) -> list[dict]:
    path_fn, has_tool_switch = SCENARIOS[scenario]
    tracker = WarningTracker(mode)
    rows = []
    for step, tip in enumerate(path_fn()):
        if has_tool_switch and step == 1:
            tracker.history.clear()  # Mid-attempt tool change: drop stale velocity history.
        result = tracker.update(tip, now=step * DT)
        rows.append({"attempt_code": attempt_code, "scenario": scenario, "mode": mode, "task": task,
            "tool": "explorer" if not has_tool_switch or step < 1 else "probe", "step": step,
            "timestamp": round(step * DT, 3), "tracking_state": "tracked",
            "tip_x": round(tip[0], 5), "tip_y": round(tip[1], 5), "tip_z": round(tip[2], 5),
            "distance": result["distance"], "predicted_distance": result["predicted_distance"],
            "level": result["level"], "warned": result["message"] is not None, "violation": result["violation"]})
    rows[-1]["attempt_violated"] = tracker.violated
    rows[-1]["attempt_violation_count"] = tracker.violation_count
    return rows


def run_all() -> tuple[list[dict], list[dict]]:
    all_rows, report = [], []
    for scenario in SCENARIOS:
        for mode in MODES:
            attempt_code = f"{scenario}-{mode}"
            rows = run_attempt(scenario, mode, "warning_study", attempt_code)
            all_rows.extend(rows)
            actual = rows[-1]["attempt_violated"]
            report.append({"attempt_code": attempt_code, "scenario": scenario, "mode": mode,
                "expected_violation": EXPECTED_VIOLATION[scenario], "actual_violation": actual,
                "pass": actual == EXPECTED_VIOLATION[scenario]})
    return all_rows, report


def write_csv(rows: list[dict], path: pathlib.Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["attempt_code", "scenario", "mode", "task", "tool", "step", "timestamp",
        "tracking_state", "tip_x", "tip_y", "tip_z", "distance", "predicted_distance", "level",
        "warned", "violation", "attempt_violated", "attempt_violation_count"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in fieldnames})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=pathlib.Path, default=ROOT / "data" / "warning_study.csv")
    args = parser.parse_args()

    rows, report = run_all()
    write_csv(rows, args.csv)
    failed = [r for r in report if not r["pass"]]
    for r in report:
        mark = "ok" if r["pass"] else "FAIL"
        print(f"[{mark}] {r['attempt_code']}: expected_violation={r['expected_violation']} actual={r['actual_violation']}")
    print(f"\n{len(report) - len(failed)}/{len(report)} acceptance checks passed. Event log: {args.csv}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
