"""Replay a gaze_log.csv (written by backend.storage.Store.log_gaze) as a simple text trace.

Usage: python tools/replay_gaze.py [path/to/gaze_log.csv] [--profile DV-XXXXXX] [--speed 1.0]

This is a minimal, honest replay: it prints each sample's time offset and where on the 9-cell
viewing grid the learner was looking, in timestamp order. It does not reconstruct video, since
the coordinates were deliberately logged without any source image (see Store.log_gaze and
backend/face.py's privacy note).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ("left", "center", "right")
ROWS = ("top", "middle", "bottom")


def cell(x: float, y: float) -> str:
    col = COLUMNS[0 if x < -0.33 else 2 if x > 0.33 else 1]
    row = ROWS[0 if y < -0.33 else 2 if y > 0.33 else 1]
    return f"{row}-{col}" if row != "middle" or col != "center" else "center"


def load(path: Path, profile_id: str | None):
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle)]
    if profile_id:
        rows = [r for r in rows if r["profile_id"] == profile_id]
    rows.sort(key=lambda r: float(r["timestamp"]))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=str(ROOT / "data" / "gaze_log.csv"))
    parser.add_argument("--profile", default=None, help="Only replay samples for this UserID")
    parser.add_argument("--speed", type=float, default=4.0, help="Playback speed multiplier (higher is faster)")
    args = parser.parse_args()
    path = Path(args.path)
    if not path.is_file():
        raise SystemExit(f"No gaze log at {path}. Run the workbench with a signed-in learner first.")
    rows = load(path, args.profile)
    if not rows:
        raise SystemExit("No matching gaze samples to replay.")
    start = float(rows[0]["timestamp"])
    previous = 0.0
    for row in rows:
        offset = float(row["timestamp"]) - start
        time.sleep(max(0.0, (offset - previous) / args.speed))
        previous = offset
        x, y = float(row["x"]), float(row["y"])
        print(f"t+{offset:6.2f}s  {row['profile_id']:12s} looking {cell(x, y):12s} (x={x:+.2f}, y={y:+.2f})")
    print(f"\nReplayed {len(rows)} samples over {previous:.1f}s of logged time.")


if __name__ == "__main__":
    main()
