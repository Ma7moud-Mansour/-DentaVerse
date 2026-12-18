"""Synthetic landmark-geometry tests for backend/face.py.

These are not measured human recognition accuracy, matching tests/test_hands.py's own disclaimer:
every signature, gaze and emotion number here comes from constructed coordinates, not real faces.
"""
import math

import pytest

from backend.face import (
    EmotionTracker, FaceIdentity, GazeTracker, face_signature, signature_distance,
)


def base_face(overrides=None):
    """478 blank points with the handful of indices face.py actually reads set to a plausible face."""
    points = [{"x": 0.5, "y": 0.5, "z": 0.0} for _ in range(478)]
    preset = {
        33: {"x": 0.35, "y": 0.45, "z": 0.0}, 263: {"x": 0.65, "y": 0.45, "z": 0.0},
        1: {"x": 0.5, "y": 0.55, "z": -0.05}, 152: {"x": 0.5, "y": 0.75, "z": 0.0},
        10: {"x": 0.5, "y": 0.25, "z": 0.0}, 61: {"x": 0.42, "y": 0.65, "z": 0.0}, 291: {"x": 0.58, "y": 0.65, "z": 0.0},
        133: {"x": 0.40, "y": 0.45, "z": 0.0}, 362: {"x": 0.60, "y": 0.45, "z": 0.0},
        159: {"x": 0.375, "y": 0.44, "z": 0.0}, 145: {"x": 0.375, "y": 0.46, "z": 0.0},
        386: {"x": 0.625, "y": 0.44, "z": 0.0}, 374: {"x": 0.625, "y": 0.46, "z": 0.0},
    }
    for i in (468, 469, 470, 471):
        preset[i] = {"x": 0.375, "y": 0.45, "z": 0.0}
    for i in (473, 474, 475, 476):
        preset[i] = {"x": 0.625, "y": 0.45, "z": 0.0}
    preset.update(overrides or {})
    for i, p in preset.items():
        points[i] = p
    return points


def test_face_signature_needs_478_points_and_is_scale_invariant():
    assert face_signature([{"x": 0, "y": 0, "z": 0}] * 10) is None
    a = face_signature(base_face())
    assert a is not None and len(a) == 10
    scaled = base_face()
    for p in scaled:
        p["x"] = 0.5 + (p["x"] - 0.5) * 2
        p["y"] = 0.5 + (p["y"] - 0.5) * 2
        p["z"] = p["z"] * 2
    b = face_signature(scaled)
    assert signature_distance(a, b) < 1e-6


def test_signature_distance_rejects_mismatched_shapes():
    with pytest.raises(ValueError):
        signature_distance([1.0], [1.0, 2.0])


def test_face_identity_enroll_and_match_additional_path_not_replacement():
    identity = FaceIdentity(threshold=0.09)
    assert identity.enroll("DV-AAAAAA", base_face()) is True
    match = identity.match(base_face())
    assert match is not None and match[0] == "DV-AAAAAA"
    far = base_face({1: {"x": 0.9, "y": 0.9, "z": 0.3}})
    assert identity.match(far) is None
    identity.forget("DV-AAAAAA")
    assert identity.match(base_face()) is None


def test_emotion_tracker_needs_five_frames_before_labelling():
    tracker = EmotionTracker(window=5)
    smile = {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9}
    for _ in range(4):
        result = tracker.observe(smile)
        assert result["label"] == "neutral"
    result = tracker.observe(smile)
    assert result["label"] == "happy"
    assert result["frames"] == 5


def test_emotion_tracker_rejects_single_frame_blink_as_tired():
    tracker = EmotionTracker(window=5)
    tracker.observe({"eyeBlinkLeft": 0.95, "eyeBlinkRight": 0.95})
    for _ in range(4):
        result = tracker.observe({})
    assert result["label"] == "neutral"


def test_gaze_tracker_center_then_left():
    tracker = GazeTracker(smoothing=1)
    center = tracker.observe(base_face())
    assert center is not None
    assert abs(center["x"]) < 0.2 and abs(center["y"]) < 0.2
    looking_left = base_face()
    for i in (468, 469, 470, 471):
        looking_left[i] = {"x": 0.36, "y": 0.45, "z": 0.0}
    for i in (473, 474, 475, 476):
        looking_left[i] = {"x": 0.61, "y": 0.45, "z": 0.0}
    left = tracker.observe(looking_left)
    assert left["x"] < center["x"]


def test_gaze_tracker_returns_none_without_eyes():
    assert GazeTracker().observe([{"x": 0, "y": 0, "z": 0}] * 478) is None
