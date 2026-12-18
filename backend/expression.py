"""Facial expression monitoring for the adaptive interface.

The vision worker runs MediaPipe Face Landmarker with blendshapes (52 muscle-movement scores, 0–1)
and sends nine of them. Only those numbers leave the worker; no face image is stored.

Classification is rule-based on Facial Action Coding System cues:

| Emotion    | Cues (blendshapes)                                        | Interface response                           |
|------------|-----------------------------------------------------------|----------------------------------------------|
| happy      | smile (AU12)                                              | encouragement, suggest a harder challenge    |
| surprised  | raised brows + wide eyes or open jaw (AU1+2, AU5, AU26)   | offer the extra detail behind the layer      |
| confused   | lowered brows (AU4), no smile, held for a few seconds     | simpler text, a hint, offer to read aloud    |
| sad        | mouth corners down (AU15) + inner brow up (AU1)           | reassuring message, calmer pace              |
| tired      | eyes closing for over a second, or yawning               | suggest a short break                        |
| neutral    | none of the above                                         | no change                                    |

Scores are smoothed and an emotion must hold for a while before the interface reacts, so a blink
or a passing grin never repaints the screen.
"""
import math

FEATURES = ("smile", "frown", "brow_down", "brow_up", "jaw_open", "eyes_closed", "eyes_wide", "squint", "mouth_press")
# MediaPipe blendshape names averaged into each feature.
BLENDSHAPES = {
    "smile": ("mouthSmileLeft", "mouthSmileRight"),
    "frown": ("mouthFrownLeft", "mouthFrownRight"),
    "brow_down": ("browDownLeft", "browDownRight"),
    "brow_up": ("browInnerUp",),
    "jaw_open": ("jawOpen",),
    "eyes_closed": ("eyeBlinkLeft", "eyeBlinkRight"),
    "eyes_wide": ("eyeWideLeft", "eyeWideRight"),
    "squint": ("eyeSquintLeft", "eyeSquintRight"),
    "mouth_press": ("mouthPressLeft", "mouthPressRight"),
}
EMOTIONS = ("neutral", "happy", "surprised", "confused", "sad", "tired")
# Seconds an emotion must hold before the interface adapts, and how long it lingers afterwards.
HOLD = {"happy": 1.0, "surprised": 0.8, "confused": 2.5, "sad": 2.0, "tired": 1.2, "neutral": 2.0}
SMOOTHING = 0.35  # weight of the newest sample in the moving average
EYES_SHUT = 0.55
YAWN = 0.55


def summarise(categories) -> dict:
    """Worker side: MediaPipe blendshape categories → the nine features (rounded)."""
    scores = {c.category_name: float(c.score) for c in categories}
    return {name: round(sum(scores.get(k, 0.0) for k in keys) / len(keys), 3) for name, keys in BLENDSHAPES.items()}


def validate(value) -> dict:
    if not isinstance(value, dict) or set(value) != set(FEATURES):
        raise ValueError("Invalid expression summary")
    out = {}
    for name in FEATURES:
        v = value[name]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1:
            raise ValueError("Expression scores must be between 0 and 1")
        out[name] = float(v)
    return out


def classify(f: dict) -> str:
    """Instantaneous emotion from smoothed features (tiredness needs duration; see ExpressionTracker)."""
    if f["smile"] >= 0.45:
        return "happy"
    if f["brow_up"] >= 0.45 and (f["eyes_wide"] >= 0.25 or f["jaw_open"] >= 0.35) and f["frown"] < 0.3:
        return "surprised"
    if f["frown"] >= 0.25 and f["brow_up"] >= 0.25:
        return "sad"
    if f["brow_down"] >= 0.35 and f["smile"] < 0.2:
        return "confused"
    return "neutral"


class ExpressionTracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.smooth: dict | None = None
        self.candidate, self.candidate_since = "neutral", None
        self.current = None
        self.shut_since = self.yawn_since = None
        self.last = None

    def update(self, features: dict | None, now: float) -> dict | None:
        """Feed one observation (None: no single face in view). Returns the published emotion or None."""
        if features is None:
            if self.last is not None and now - self.last > 2.0:
                self.reset()
            return self.current
        self.last = now
        if self.smooth is None:
            self.smooth = dict(features)
        else:
            self.smooth = {k: (1 - SMOOTHING) * self.smooth[k] + SMOOTHING * features[k] for k in FEATURES}
        # Tiredness uses the raw signal over time: eyes held shut (not a blink) or a yawn.
        self.shut_since = (self.shut_since or now) if features["eyes_closed"] >= EYES_SHUT else None
        self.yawn_since = (self.yawn_since or now) if features["jaw_open"] >= YAWN and features["smile"] < 0.3 else None
        tired = (self.shut_since is not None and now - self.shut_since >= 1.0) or (self.yawn_since is not None and now - self.yawn_since >= 1.2)
        label = "tired" if tired else classify(self.smooth)
        if label != self.candidate:
            self.candidate, self.candidate_since = label, now
        elif self.candidate_since is None:
            self.candidate_since = now
        held = now - self.candidate_since
        if (self.current is None or self.current["label"] != label) and held >= HOLD[label]:
            self.current = {"label": label, "since": now, "score": round(self._strength(label), 2)}
        elif self.current is not None and self.current["label"] == label:
            self.current["score"] = round(self._strength(label), 2)
        return self.current

    def _strength(self, label: str) -> float:
        f = self.smooth
        return {"happy": f["smile"], "surprised": (f["brow_up"] + max(f["eyes_wide"], f["jaw_open"])) / 2,
                "confused": f["brow_down"], "sad": (f["frown"] + f["brow_up"]) / 2,
                "tired": max(f["eyes_closed"], f["jaw_open"]), "neutral": 1 - max(f[k] for k in ("smile", "brow_down", "frown"))}[label]
