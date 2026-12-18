"""Face-based context: a coarse identity signature, a 5-frame-smoothed expression read, and gaze.

Pure landmark geometry, independent of the camera driver, so every rule here is unit-tested
without a webcam or a MediaPipe model file -- the same split already used for PoseTracker and
HandTracker. The worker feeds real MediaPipe FaceLandmarker output into these classes; nothing
here imports mediapipe or opens a camera.

Honesty note: `FaceSignature` is a handful of normalized distances between face-mesh landmarks,
compared with a Euclidean threshold. It is a coarse, explainable match -- not a trained face-
recognition model -- and it is an *additional* identification path alongside the Bluetooth
UserID, never a replacement for it.
"""
import math
from collections import deque

# MediaPipe FaceLandmarker (478 points, refine_landmarks=True) indices used for the signature.
LEFT_EYE_OUTER, RIGHT_EYE_OUTER = 33, 263
NOSE_TIP, CHIN, FOREHEAD = 1, 152, 10
MOUTH_LEFT, MOUTH_RIGHT = 61, 291
REQUIRED_INDICES = (LEFT_EYE_OUTER, RIGHT_EYE_OUTER, NOSE_TIP, CHIN, FOREHEAD, MOUTH_LEFT, MOUTH_RIGHT)

LEFT_IRIS, RIGHT_IRIS = (468, 469, 470, 471), (473, 474, 475, 476)
LEFT_EYE_CORNERS, RIGHT_EYE_CORNERS = (33, 133), (362, 263)
LEFT_EYE_LIDS, RIGHT_EYE_LIDS = (159, 145), (386, 374)

DEFAULT_MATCH_THRESHOLD = 0.09


def _xyz(landmarks, index):
    p = landmarks[index]
    return (p["x"], p["y"], p["z"])


def _dist(a, b):
    return math.dist(a, b)


def face_signature(landmarks: list[dict]) -> list[float] | None:
    """A translation/scale-invariant vector of distances, or None if landmarks are incomplete."""
    if len(landmarks) < 478 or not all(
        all(math.isfinite(landmarks[i][k]) for k in ("x", "y", "z")) for i in REQUIRED_INDICES
    ):
        return None
    scale = _dist(_xyz(landmarks, LEFT_EYE_OUTER), _xyz(landmarks, RIGHT_EYE_OUTER))
    if scale < 1e-6:
        return None
    pairs = [
        (LEFT_EYE_OUTER, NOSE_TIP), (RIGHT_EYE_OUTER, NOSE_TIP), (NOSE_TIP, CHIN),
        (NOSE_TIP, FOREHEAD), (MOUTH_LEFT, MOUTH_RIGHT), (MOUTH_LEFT, NOSE_TIP),
        (MOUTH_RIGHT, NOSE_TIP), (CHIN, FOREHEAD), (LEFT_EYE_OUTER, MOUTH_LEFT), (RIGHT_EYE_OUTER, MOUTH_RIGHT),
    ]
    return [round(_dist(_xyz(landmarks, a), _xyz(landmarks, b)) / scale, 6) for a, b in pairs]


def signature_distance(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("Signatures of different shape cannot be compared")
    return math.dist(a, b)


class FaceIdentity:
    """Enrolled signatures keyed by profile id; `match` returns the closest id under threshold."""

    def __init__(self, threshold: float = DEFAULT_MATCH_THRESHOLD):
        self.threshold = threshold
        self.enrolled: dict[str, list[float]] = {}

    def enroll(self, profile_id: str, landmarks: list[dict]) -> bool:
        signature = face_signature(landmarks)
        if signature is None:
            return False
        self.enrolled[profile_id] = signature
        return True

    def forget(self, profile_id: str) -> None:
        self.enrolled.pop(profile_id, None)

    def match(self, landmarks: list[dict]) -> tuple[str, float] | None:
        signature = face_signature(landmarks)
        if signature is None or not self.enrolled:
            return None
        best_id, best_distance = min(
            ((pid, signature_distance(signature, sig)) for pid, sig in self.enrolled.items()),
            key=lambda item: item[1],
        )
        return (best_id, best_distance) if best_distance <= self.threshold else None


# Blendshape categories MediaPipe FaceLandmarker reports when output_face_blendshapes=True.
EMOTION_RULES = (
    # (label, blendshapes checked, minimum average score)
    ("happy", ("mouthSmileLeft", "mouthSmileRight"), 0.45),
    ("surprised", ("browInnerUp", "jawOpen"), 0.45),
    ("confused", ("browDownLeft", "browDownRight"), 0.4),
    ("tired", ("eyeBlinkLeft", "eyeBlinkRight"), 0.35),
)


class EmotionTracker:
    """Averages blendshape scores over a short window (5 frames by default) before labelling.

    A single frame of a blink or a smirk is noise; the brief asks to only call an expression
    once it holds for about 5 frames, which also matches the fatigue-coach's "sustained, not
    instantaneous" philosophy already used for arm fatigue.
    """

    def __init__(self, window: int = 5):
        self.window = window
        self.frames: deque[dict] = deque(maxlen=window)

    def reset(self):
        self.frames.clear()

    def observe(self, blendshapes: dict) -> dict:
        self.frames.append(blendshapes)
        names = {name for frame in self.frames for name in frame}
        averaged = {name: sum(frame.get(name, 0.0) for frame in self.frames) / len(self.frames) for name in names}
        label, best_score = "neutral", 0.0
        if len(self.frames) == self.window:
            for candidate, keys, minimum in EMOTION_RULES:
                score = sum(averaged.get(k, 0.0) for k in keys) / len(keys)
                if score >= minimum and score > best_score:
                    label, best_score = candidate, score
        return {"label": label, "score": round(best_score, 3), "frames": len(self.frames), "averaged": averaged}


def _iris_center(landmarks, indices):
    xs = [landmarks[i]["x"] for i in indices]
    ys = [landmarks[i]["y"] for i in indices]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def eye_gaze(landmarks: list[dict], corners, lids, iris) -> tuple[float, float] | None:
    if len(landmarks) < 478:
        return None
    left_corner, right_corner = landmarks[corners[0]], landmarks[corners[1]]
    top_lid, bottom_lid = landmarks[lids[0]], landmarks[lids[1]]
    width = right_corner["x"] - left_corner["x"]
    height = bottom_lid["y"] - top_lid["y"]
    if abs(width) < 1e-6 or abs(height) < 1e-6:
        return None
    iris_x, iris_y = _iris_center(landmarks, iris)
    gaze_x = ((iris_x - left_corner["x"]) / width) * 2 - 1
    gaze_y = ((iris_y - top_lid["y"]) / height) * 2 - 1
    return (max(-1.5, min(1.5, gaze_x)), max(-1.5, min(1.5, gaze_y)))


class GazeTracker:
    """Normalized gaze direction in [-1, 1] per axis, averaged over both eyes and smoothed briefly."""

    def __init__(self, smoothing: int = 4):
        self.smoothing = smoothing
        self.samples: deque[tuple[float, float]] = deque(maxlen=smoothing)

    def reset(self):
        self.samples.clear()

    def observe(self, landmarks: list[dict]) -> dict | None:
        left = eye_gaze(landmarks, LEFT_EYE_CORNERS, LEFT_EYE_LIDS, LEFT_IRIS)
        right = eye_gaze(landmarks, RIGHT_EYE_CORNERS, RIGHT_EYE_LIDS, RIGHT_IRIS)
        if left is None and right is None:
            return None
        pairs = [p for p in (left, right) if p is not None]
        x = sum(p[0] for p in pairs) / len(pairs)
        y = sum(p[1] for p in pairs) / len(pairs)
        self.samples.append((x, y))
        sx = sum(s[0] for s in self.samples) / len(self.samples)
        sy = sum(s[1] for s in self.samples) / len(self.samples)
        return {"x": round(sx, 4), "y": round(sy, 4), "samples": len(self.samples)}
