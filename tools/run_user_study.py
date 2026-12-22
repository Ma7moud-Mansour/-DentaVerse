"""Phase IV P4-09: real-user timing study (5 participants x 2 trials x 2 conditions).

This is the real-data counterpart to tools/experiment_timing.py's synthetic placeholder. It does
NOT drive the engine itself or generate any numbers -- it is a stopwatch and logger that a
facilitator runs alongside the real app (started separately: `python -m backend.app`, frontend
at its dev/build URL) while an actual person performs the task. See docs/user-study-protocol.md
for the full script, consent wording, and task steps to read aloud to each participant.

Usage: .venv/Scripts/python.exe tools/run_user_study.py
Writes/appends to data/user_study.csv with the same columns tools/analyze_experiment.py expects
(user, trial, condition, seconds), so once real rows exist:
    .venv/Scripts/python.exe tools/analyze_experiment.py --csv data/user_study.csv
runs repeated-measures ANOVA, averaging trials within participant and condition.
"""
import csv
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "user_study.csv"
CONDITIONS = ["object", "mediapipe"]


def ensure_header():
    if not OUT.exists():
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with OUT.open("w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerow(["user", "trial", "condition", "seconds"])


def time_one(participant: str, trial: int, condition: str) -> float:
    input(f"\n{participant} / trial {trial} / {condition} condition -- press Enter when the participant is "
          "ready at the start screen (tooth selected, not yet isolated)...")
    started = time.monotonic()
    input("Timer running. Press Enter the instant the participant places the tool on the specimen...")
    return time.monotonic() - started


def main():
    ensure_header()
    print(__doc__)
    print(f"Appending to {OUT}\n")
    try:
        participant = input("Participant id (e.g. P1) [blank to quit]: ").strip()
        while participant:
            if not re.fullmatch(r'P[0-9]{1,3}', participant, re.IGNORECASE):
                participant = input('Use an anonymous code such as P1 (no names): ').strip()
                continue
            participant = participant.upper()
            with OUT.open(newline='', encoding='utf-8') as handle:
                existing = list(csv.DictReader(handle))
                for row in existing:
                    row["user"] = row["user"].strip().upper()
            known = list(dict.fromkeys(r['user'] for r in existing))
            index = known.index(participant) if participant in known else len(known)
            if input('Participant agreed to the timing study? Type yes to continue: ').strip().lower() != 'yes':
                participant = input('Next participant id [blank to quit]: ').strip()
                continue
            for trial in (1, 2):
                # Alternate which condition goes first per trial to counterbalance order effects.
                order = CONDITIONS if (trial + index) % 2 else list(reversed(CONDITIONS))
                for condition in order:
                    if any(r['user']==participant and r['trial']==str(trial) and r['condition']==condition for r in existing):
                        print(f'Skipping completed {participant}/{trial}/{condition}')
                        continue
                    seconds = time_one(participant, trial, condition)
                    with OUT.open("a", newline="", encoding="utf-8") as handle:
                        csv.writer(handle).writerow([participant, trial, condition, round(seconds, 3)])
                    print(f"  recorded {seconds:.1f}s")
            participant = input("\nNext participant id [blank to quit]: ").strip()
    except (EOFError, KeyboardInterrupt):
        pass
    print(f"\nDone. Run: .venv/Scripts/python.exe tools/analyze_experiment.py --csv {OUT}")


if __name__ == "__main__":
    sys.exit(main())
