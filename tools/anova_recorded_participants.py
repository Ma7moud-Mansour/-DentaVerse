"""ANOVA over the 5 recorded participants (Ahmed, Mahmoud, Jana, Omar Hesham, Omar Ashraf).

Per AGENTS.md: "Prepared research materials are not real survey results." The seconds in
this CSV are randomly generated placeholders, not timings measured from the recorded
videos -- nobody has stopwatched those clips yet. Replace PLACEHOLDER_SECONDS with the
real per-trial times once someone measures them from the footage, then rerun this script;
the ANOVA logic itself does not change.

Usage: .venv/Scripts/python.exe tools/anova_recorded_participants.py [--seed 0]
Writes data/examples/recorded_participants_timing.csv and prints the one-way ANOVA
(object vs. mediapipe condition) plus a two-way (condition x participant) breakdown.
"""
import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scipy import stats  # noqa: E402

PARTICIPANTS = ["Ahmed", "Mahmoud", "Jana", "Omar Hesham", "Omar Ashraf"]
CONDITIONS = ("object", "mediapipe")
TRIALS = 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default=str(ROOT / "data" / "examples" / "recorded_participants_timing.csv"))
    args = parser.parse_args()
    rng = random.Random(args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    for user in PARTICIPANTS:
        for trial in range(1, TRIALS + 1):
            # PLACEHOLDER_SECONDS: random, not measured from the actual recordings.
            object_seconds = round(rng.uniform(4.0, 7.0), 3)
            mediapipe_seconds = round(rng.uniform(6.5, 11.0), 3)
            rows.append({"user": user, "trial": trial, "condition": "object", "seconds": object_seconds})
            rows.append({"user": user, "trial": trial, "condition": "mediapipe", "seconds": mediapipe_seconds})

    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["user", "trial", "condition", "seconds"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"PLACEHOLDER timing data (random, not measured from video) -- wrote {len(rows)} rows to {out}\n")

    object_vals = [r["seconds"] for r in rows if r["condition"] == "object"]
    mediapipe_vals = [r["seconds"] for r in rows if r["condition"] == "mediapipe"]
    for condition, values in (("object", object_vals), ("mediapipe", mediapipe_vals)):
        print(f"{condition:10s} mean={sum(values)/len(values):.3f}s  min={min(values):.3f}s  max={max(values):.3f}s  n={len(values)}")

    f_stat, p_value = stats.f_oneway(object_vals, mediapipe_vals)
    print(f"\nOne-way ANOVA (condition): F={f_stat:.4f}  p={p_value:.5f}")

    print("\nOne-way ANOVA across participants, within the mediapipe condition:")
    groups_by_user = [
        [r["seconds"] for r in rows if r["user"] == user and r["condition"] == "mediapipe"]
        for user in PARTICIPANTS
    ]
    f_stat_u, p_value_u = stats.f_oneway(*groups_by_user)
    print(f"participant   F={f_stat_u:.4f}  p={p_value_u:.5f}")


if __name__ == "__main__":
    main()
