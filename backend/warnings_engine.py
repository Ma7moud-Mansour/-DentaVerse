"""EXTRA-WARNING-01: a formal near-miss warning-rule system for probing practice.

Scope, per the team's own brief (DentaVerse_Team_Brief.pdf): three comparison display modes
(A = silent/off, B = distance-based, C = predictive), evaluated against a fixed set of synthetic
acceptance scenarios (approach, retreat, parallel pass, tool switch, jitter near the boundary),
logging attempt-level events (no participant identity) for later analysis. This module is the
pure decision logic; tools/warning_study.py runs the deterministic scenarios against it and
writes the event log. Named backend.warnings_engine, not backend.warnings, so it is never
confused with Python's own stdlib `warnings` module.

A real-time live-session integration (streaming the Three.js tool tip into this engine during
play) is a natural next step but is out of scope here -- see PROGRESS.md.
"""
import math
from collections import deque

MODES = ("off", "distance", "predictive")
LEVELS = ("safe", "caution", "violation")

# A single fixed training danger zone near the cervical margin, in the tooth's own local
# coordinate space (the same space Specimen.jsx already probes contact points against). Not a
# real nerve/pulp segmentation -- an illustrative "sensitive area" for warning-rule practice,
# consistent with the project's existing dentin/pulp illustrative-view disclosure.
DANGER_ZONE = {"center": (0.0, -0.62, 0.18), "radius": 0.05}
CAUTION_MULTIPLIER = 1.6  # Distance mode warns inside radius * this, before an actual breach.
PREDICTION_LOOKAHEAD = 0.12  # Seconds of extrapolated travel predictive mode looks ahead.
HISTORY_SIZE = 5
VELOCITY_BASELINE = 0.045  # Seconds; frame-to-frame velocity at 30 Hz is mostly landmark noise.


def _distance(a, b):
    return math.dist(a, b)


class WarningTracker:
    """One instance per probing attempt. Call update() once per tip-position sample."""

    def __init__(self, mode: str, zone: dict = DANGER_ZONE):
        if mode not in MODES:
            raise ValueError(f"Unknown warning mode: {mode!r}")
        self.mode = mode
        self.zone = zone
        self.history = deque(maxlen=HISTORY_SIZE)
        self.violated = False
        self.violation_count = 0
        self.last_level = "safe"

    def update(self, tip: tuple, now: float) -> dict:
        distance = _distance(tip, self.zone["center"]) - self.zone["radius"]
        violation = distance <= 0
        if violation:
            self.violation_count += 1
        self.violated = self.violated or violation

        predicted_distance = None
        if self.mode == "predictive" and self.history:
            last_tip, last_time = next((sample for sample in reversed(self.history)
                                        if now - sample[1] >= VELOCITY_BASELINE), self.history[0])
            dt = now - last_time
            if dt > 0:
                velocity = tuple((tip[i] - last_tip[i]) / dt for i in range(3))
                projected = tuple(tip[i] + velocity[i] * PREDICTION_LOOKAHEAD for i in range(3))
                predicted_distance = _distance(projected, self.zone["center"]) - self.zone["radius"]
        self.history.append((tip, now))

        level, message = self._classify(distance, predicted_distance, violation)
        self.last_level = level
        return {"distance": round(distance, 5), "predicted_distance": None if predicted_distance is None else round(predicted_distance, 5),
            "level": level, "message": message, "violation": violation}

    def _classify(self, distance, predicted_distance, violation):
        if violation:
            return "violation", "Contact inside the marked boundary." if self.mode != "off" else None
        if self.mode == "off":
            return "safe", None
        caution_radius = self.zone["radius"] * (CAUTION_MULTIPLIER - 1)
        if self.mode == "distance":
            if distance <= caution_radius:
                return "caution", "Approaching the marked boundary -- ease off."
            return "safe", None
        # predictive: warn either on the same proximity basis as distance mode, or earlier
        # when the current trajectory projects into the zone before actual proximity does.
        if distance <= caution_radius:
            return "caution", "Approaching the marked boundary -- ease off."
        if predicted_distance is not None and predicted_distance <= 0:
            return "caution", "Current path heads toward the boundary -- adjust now."
        return "safe", None
