"""Deterministic bimanual tracking-loss replay grid for DentaVerse's own hand pipeline.

Runs the UNMODIFIED production classes end to end -- backend.hands.HandTracker,
backend.hands.validate_hands, backend.hand_control.HandControl -- on synthetic
21-landmark two-hand sequences, bypassing camera capture, transport, and the
browser. This is a controller-level engineering study, not a human-subjects
result: see AGENTS.md's distinction between synthetic sensor events and live
camera evidence. It establishes, for our own codebase, the same kind of
freshness/re-arming baseline that DentaVerse__A_Context_Aware_... (Morsy et al.)
reports for a comparable architecture, so our project can cite a matching
first-party measurement rather than only theirs.

Factorial grid (4 factors x levels = 32 configurations) x 3 input conditions
(continuous baseline, omitted, repeated-stale) = 96 deterministic replays.

Usage: .venv/Scripts/python.exe tools/bimanual_replay.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.hand_control import HandControl  # noqa: E402
from backend.hands import HandTracker, validate_hands  # noqa: E402

ASPECT = 4 / 3
DT = 1 / 15
SIGNALS = json.loads((ROOT / "tests/fixtures/hand-signals-synthetic.json").read_text())
BASE_CENTER = {"left": 0.32, "right": 0.68}

FACTORS = {
    "affected": ("left", "right"),
    "direction": (-1, 1),
    "step": (0.01, 0.02),
    "altered": (1, 3, 6, 12),
}
CONDITIONS = ("continuous", "omitted", "repeated")


def _detection(side: str, cx: float, cy: float = 0.569) -> dict:
    """Raw MediaPipe-shaped detection for an already-gripping (fist) hand."""
    base = next(h for h in SIGNALS["fist"] if h["id"] == side)
    dx, dy = cx - base["center"]["x"], cy - base["center"]["y"]
    landmarks = [{"x": p["x"] + dx, "y": p["y"] + dy, "z": p.get("z", 0.0)} for p in base["landmarks"]]
    return {"handedness": side, "score": 0.95, "landmarks": landmarks}


def _open_detection(side: str) -> dict:
    base = next(h for h in SIGNALS["open"] if h["id"] == side)
    return {"handedness": side, "score": 0.95, "landmarks": [dict(p) for p in base["landmarks"]]}


class Session:
    """Minimal session dict + HandControl wiring matching backend.engine's bimanual path."""

    def __init__(self):
        self.now = 0.0
        self.tracker = HandTracker()
        self.controller = HandControl(clock=lambda: self.now)
        self.session = {
            "tool": "mirror",
            "hand_response": 0.55,
            "rotation": {"yaw": 0.0, "pitch": 0.0, "roll": 0.0},
            "zoom": 1.0,
            "tool_position": {"x": 0.0, "y": 0.0, "z": 0.0},
            "tool_rotation": {"yaw": 0.0, "pitch": 0.0, "roll": 0.0},
        }

    def frame(self, detections: list[dict]) -> dict:
        self.now += DT
        raw_hands = self.tracker.update(detections, self.now, ASPECT)
        hands = validate_hands(raw_hands)
        actions, _feedback = self.controller.step(self.session, hands, "right", ("replay", 0, self.session["tool"]), ASPECT)
        for kind, payload in actions:
            if kind == "rotate":
                self.session["rotation"].update(payload)
            elif kind == "move_tool":
                for key in ("x", "y", "z"):
                    if key in payload:
                        self.session["tool_position"][key] = payload[key]
                for key in ("yaw", "pitch", "roll"):
                    if key in payload:
                        self.session["tool_rotation"][key] = payload[key]
        return {
            "yaw": self.session["rotation"]["yaw"],
            "tool_x": self.session["tool_position"]["x"],
        }

    def value_for(self, affected: str, sample: dict) -> float:
        return sample["yaw"] if affected == "left" else sample["tool_x"]


def run(condition: str, affected: str, direction: int, step: float, altered: int) -> list[dict]:
    """Replays one configuration; returns both coordinates (yaw, tool_x) after every sample."""
    sess = Session()
    cx = dict(BASE_CENTER)
    series: list[dict] = []

    def both():
        dets = [_detection(side, cx[side]) for side in ("left", "right")]
        series.append(sess.frame(dets))

    for _ in range(5):
        sess.frame([_open_detection("left"), _open_detection("right")])
    for _ in range(5):
        both()
    for _ in range(4):
        cx[affected] += direction * step
        both()

    last_affected_detection = _detection(affected, cx[affected])
    opposite = "left" if affected == "right" else "right"
    for _ in range(altered):
        if condition == "continuous":
            cx[affected] += direction * step
            both()
        elif condition == "omitted":
            series.append(sess.frame([_detection(opposite, cx[opposite])]))
        elif condition == "repeated":
            series.append(sess.frame([_detection(opposite, cx[opposite]), last_affected_detection]))
        else:
            raise ValueError(condition)

    for _ in range(4):
        cx[affected] += direction * step
        both()
    return series


def first_return_ratio(continuous: list[dict], test: list[dict], return_index: int, key: str) -> float:
    cont_delta = abs(continuous[return_index][key] - continuous[return_index - 1][key])
    test_delta = abs(test[return_index][key] - test[return_index - 1][key])
    if cont_delta < 1e-9:
        return float("nan")
    return test_delta / cont_delta


def main() -> dict:
    grid = [
        {"affected": a, "direction": d, "step": s, "altered": n}
        for a in FACTORS["affected"]
        for d in FACTORS["direction"]
        for s in FACTORS["step"]
        for n in FACTORS["altered"]
    ]
    assert len(grid) == 32

    ratios_by_altered: dict[int, list[float]] = {n: [] for n in FACTORS["altered"]}
    frozen_during_omission = 0
    omission_runs = 0
    opposite_hand_exact = 0
    opposite_hand_checks = 0
    replay_count = 0

    for cfg in grid:
        return_index = 5 + 4 + cfg["altered"]  # index into `series` (post-open-palm) of the first post-interruption sample
        affected_key = "yaw" if cfg["affected"] == "left" else "tool_x"
        opposite_key = "tool_x" if cfg["affected"] == "left" else "yaw"
        continuous = run("continuous", **cfg)
        for condition in CONDITIONS:
            replay_count += 1
            if condition == "continuous":
                continue
            series = run(condition, **cfg)
            if condition == "omitted":
                omission_runs += 1
                pre = continuous[5 + 3][affected_key]
                held = [s[affected_key] for s in series[5 + 4 : 5 + 4 + cfg["altered"]]]
                if all(abs(v - pre) < 1e-9 for v in held):
                    frozen_during_omission += 1
            if condition == "repeated":
                ratio = first_return_ratio(continuous, series, return_index, affected_key)
                ratios_by_altered[cfg["altered"]].append(ratio)
            opposite_hand_checks += 1
            if all(abs(a[opposite_key] - b[opposite_key]) < 1e-9 for a, b in zip(continuous, series)):
                opposite_hand_exact += 1

    median_ratio_by_altered = {
        n: round(statistics.median(v for v in vals if v == v), 2)  # filter NaN
        for n, vals in ratios_by_altered.items()
    }

    report = {
        "replays": replay_count,
        "configurations": len(grid),
        "omission_runs": omission_runs,
        "frozen_during_omission": frozen_during_omission,
        "frozen_during_omission_rate": round(frozen_during_omission / omission_runs, 4) if omission_runs else None,
        "opposite_hand_checks": opposite_hand_checks,
        "opposite_hand_exact": opposite_hand_exact,
        "opposite_hand_exact_rate": round(opposite_hand_exact / opposite_hand_checks, 4) if opposite_hand_checks else None,
        "median_first_return_step_ratio_by_altered_samples": median_ratio_by_altered,
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=pathlib.Path, default=None)
    args = parser.parse_args()
    result = main()
    text = json.dumps(result, indent=2)
    print(text)
    if args.json:
        args.json.write_text(text)
