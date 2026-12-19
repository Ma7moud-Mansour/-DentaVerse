"""Validates raw hand-landmark detections reported by the browser-camera bridge.

The bridge (frontend/src/BrowserCamera.jsx) runs Google's MediaPipe Hand Landmarker inside the
browser via WASM against the visitor's own camera (no image ever leaves their machine) and sends
only the resulting 21-point-per-hand landmark coordinates here. This mirrors exactly the
"detections" shape backend/workers/vision.py already builds from its own (local-machine) camera,
so the untouched, already-tested backend.hands.HandTracker.update() can process either source
identically. This module only validates the externally-supplied shape before it reaches that
pipeline -- an untrusted browser client must not be able to smuggle malformed or oversized data in.
"""
import math

MAX_HANDS = 2
LANDMARKS_PER_HAND = 21


def _finite(value, lower, upper):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and lower <= value <= upper


def validate_browser_detections(raw) -> list[dict]:
    if not isinstance(raw, list) or len(raw) > MAX_HANDS:
        raise ValueError("Expected at most two hand detections")
    detections = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Invalid hand detection")
        handedness = item.get("handedness")
        if handedness not in {"left", "right"}:
            raise ValueError("Invalid handedness")
        score = item.get("score", 1.0)
        if not _finite(score, 0, 1):
            raise ValueError("Invalid detection score")
        landmarks = item.get("landmarks")
        if not isinstance(landmarks, list) or len(landmarks) != LANDMARKS_PER_HAND:
            raise ValueError("Expected 21 landmarks per hand")
        points = []
        for point in landmarks:
            if not isinstance(point, dict):
                raise ValueError("Invalid landmark point")
            x, y, z = point.get("x"), point.get("y"), point.get("z")
            if not (_finite(x, -2, 3) and _finite(y, -2, 3) and _finite(z, -2, 2)):
                raise ValueError("Invalid landmark coordinates")
            points.append({"x": round(float(x), 6), "y": round(float(y), 6), "z": round(float(z), 6)})
        detections.append({"handedness": handedness, "score": float(score), "landmarks": points, "world": None})
    return detections
