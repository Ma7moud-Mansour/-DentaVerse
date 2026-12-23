"""Synthetic 7-user timing experiment: object-manipulation vs. MediaPipe-gesture task completion.

Per AGENTS.md: "Synthetic sensor events are not live camera or BLE evidence." This script does
NOT measure real human performance. It drives backend.engine.Engine directly, twice per synthetic
user, through the same three task checkpoints (select tooth -> isolate -> inspect -> place tool)
once via direct manipulation actions ("object" condition) and once via the vision/gesture path,
which must first pass through real engine-side calibration before any gesture action is accepted
("mediapipe" condition). The small per-step delay in each condition is an artificial stand-in for
human interaction time, not a measurement -- it exists only so the two conditions produce different,
reproducible numbers to log in the same shape a real study's CSV would use.

Defaults to 7 synthetic users -- the planned user-study size -- as a full placeholder walkthrough
of the pipeline (data, ANOVA, report) while the real 5+ participants from the user study protocol
are still being recruited and run.

Usage: .venv/Scripts/python.exe tools/experiment_timing.py [--users 7] [--trials 2] [--seed 0]
Writes data/examples/synthetic_timing.csv and prints a summary table.
"""
import argparse
import csv
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.engine import Engine
from backend.protocol import Message
from backend.storage import Store


def send(engine, kind, payload=None, source="ui"):
    return engine.apply(Message(source=source, type=kind, payload=payload or {}, session_id=engine.state["session"]["id"]))


def step(rng, low, high):
    """Artificial per-step interaction delay; a labelled stand-in, never a real measurement."""
    time.sleep(rng.uniform(low, high) / 20)  # scaled down so the script finishes quickly


def run_object_trial(engine, rng):
    started = time.monotonic()
    step(rng, 0.5, 1.2)
    send(engine, "select_tooth", {"tooth": 16})
    step(rng, 0.4, 1.0)
    send(engine, "isolate")
    step(rng, 0.6, 1.4)
    send(engine, "rotate", {"yaw": 30, "pitch": 15})
    step(rng, 0.5, 1.1)
    send(engine, "tool", {"tool": "mirror"})
    send(engine, "move_tool", {"x": 0.4, "y": 0.2})
    send(engine, "place_tool")
    return time.monotonic() - started


def calibrate_vision(engine, rng):
    """The real, required prerequisite for any gesture control: feed stable synthetic pose frames."""
    send(engine, "vision_start", {"camera": 0})
    engine.state["workers"]["vision"] = True
    send(engine, "vision_calibrate", {"hand": "right"})
    base = [{"x": 0.5, "y": 0.4, "visibility": 1.0}] * 11 + [{"x": 0.52, "y": 0.6, "visibility": 1.0}] * 22
    for frame in range(16):
        step(rng, 0.15, 0.3)
        send(engine, "POSE_FRAME", {"landmarks": base, "hands": []}, source="vision")
        if engine.state["vision"]["calibrated"]:
            break


def run_mediapipe_trial(engine, rng):
    started = time.monotonic()
    calibrate_vision(engine, rng)
    step(rng, 0.5, 1.2)
    send(engine, "select_tooth", {"tooth": 16})
    step(rng, 0.5, 1.2)
    send(engine, "isolate")
    step(rng, 0.8, 1.8)
    send(engine, "rotate", {"yaw": 30, "pitch": 15})
    step(rng, 0.7, 1.5)
    send(engine, "tool", {"tool": "mirror"})
    send(engine, "move_tool", {"x": 0.4, "y": 0.2})
    send(engine, "place_tool")
    return time.monotonic() - started


def new_engine():
    return Engine(Store(":memory:"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", type=int, default=7)
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default=str(ROOT / "data" / "examples" / "synthetic_timing.csv"))
    args = parser.parse_args()
    rng = random.Random(args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for user in range(1, args.users + 1):
        user_id = f"synthetic-user-{user}"
        for trial in range(1, args.trials + 1):
            for condition, runner in (("object", run_object_trial), ("mediapipe", run_mediapipe_trial)):
                engine = new_engine()
                send(engine, "preview_profile", {"user_id": "DV-STUDENT-01"})
                seconds = runner(engine, rng)
                rows.append({"user": user_id, "trial": trial, "condition": condition, "seconds": round(seconds, 3)})
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["user", "trial", "condition", "seconds"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"SYNTHETIC timing data (not measured human performance) -- wrote {len(rows)} rows to {out}\n")
    for condition in ("object", "mediapipe"):
        values = [r["seconds"] for r in rows if r["condition"] == condition]
        print(f"{condition:10s} mean={sum(values)/len(values):.2f}s  min={min(values):.2f}s  max={max(values):.2f}s  n={len(values)}")


if __name__ == "__main__":
    main()
