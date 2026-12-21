"""Face identification: capture the learner's UserID from their face.

The vision worker finds one face with OpenCV YuNet, aligns it on its five landmarks and turns it
into a 128-number SFace embedding. Only that embedding travels to the coordinator; no face image
is stored or sent. The coordinator keeps one averaged embedding per enrolled learner (SQLite) and
matches new embeddings by cosine similarity.
"""
import math
from pathlib import Path

DIMENSIONS = 128
# SFace's published operating point for cosine similarity is 0.363. A slightly stricter threshold
# plus a margin over the runner-up keeps a stranger from signing in as an enrolled learner.
MATCH_THRESHOLD = 0.42
MATCH_MARGIN = 0.06
CONFIRMATIONS = 2          # consecutive matching observations before signing in
# Was 3: real lighting/angle noise between the enrolment shot and a later sign-in attempt
# occasionally drops one frame below MATCH_THRESHOLD, which reset the streak and meant sign-in
# looked like it "recognised the right name but never actually signed in".
ENROLL_SAMPLES = 5         # observations averaged into an enrolment
ENROLL_SPACING = 0.4       # seconds between enrolment samples
ENROLL_CONSISTENCY = 0.4   # a sample far from the others means someone else stepped in
# Kept at or below MATCH_THRESHOLD: enrolment (same sitting, same lighting) should not demand
# more agreement between samples than day-to-day sign-in already accepts across sessions, or
# ordinary pose variation keeps tripping the reset and enrolment never finishes.
LEAVE_AFTER = 3.0          # seconds without a face before a signed-out learner may sign in again


def validate_embedding(value) -> list[float]:
    if not isinstance(value, list) or len(value) != DIMENSIONS:
        raise ValueError("Face embedding must have 128 numbers")
    numbers = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) or abs(item) > 10:
            raise ValueError("Invalid face embedding value")
        numbers.append(float(item))
    return normalise(numbers)


def normalise(vector: list[float]) -> list[float]:
    length = math.sqrt(sum(v * v for v in vector))
    if length < 1e-6:
        raise ValueError("Empty face embedding")
    return [v / length for v in vector]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def mean_embedding(samples: list[list[float]]) -> list[float]:
    return normalise([sum(column) / len(samples) for column in zip(*samples)])


def best_match(embedding: list[float], gallery: dict[str, list[float]]) -> tuple[str | None, float]:
    """Return (user_id, score) of an accepted match, or (None, best score)."""
    scores = sorted(((cosine(embedding, stored), user_id) for user_id, stored in gallery.items()), reverse=True)
    if not scores:
        return None, 0.0
    best, user_id = scores[0]
    runner_up = scores[1][0] if len(scores) > 1 else -1.0
    if best >= MATCH_THRESHOLD and best - runner_up >= MATCH_MARGIN:
        return user_id, best
    return None, best


class FaceEmbedder:
    """Worker side: one camera frame in, one embedding out (or None). Requires OpenCV ≥ 4.8."""

    def __init__(self, detector_model: str | Path, recognizer_model: str | Path):
        import cv2

        self.cv2 = cv2
        self.detector = cv2.FaceDetectorYN.create(str(detector_model), "", (640, 480), 0.85, 0.3, 5)
        self.recognizer = cv2.FaceRecognizerSF.create(str(recognizer_model), "")
        self.size = (640, 480)

    def embed(self, frame) -> dict:
        """Summarise a BGR frame: how many faces YuNet sees and, for exactly one, its embedding."""
        height, width = frame.shape[:2]
        if (width, height) != self.size:
            self.detector.setInputSize((width, height))
            self.size = (width, height)
        _, faces = self.detector.detect(frame)
        faces = [] if faces is None else [f for f in faces if f[2] * f[3] >= (0.06 * width) ** 2]
        if len(faces) != 1:
            return {"count": min(len(faces), 10), "embedding": None}
        feature = self.recognizer.feature(self.recognizer.alignCrop(frame, faces[0]))
        vector = normalise([float(v) for v in feature.flatten()])
        return {"count": 1, "embedding": [round(v, 5) for v in vector], "score": round(float(faces[0][-1]), 3)}
