"""YOLOv8 object detection/tracking wrapper. Only class labels and normalized box geometry
leave this module -- never raw image data, matching the privacy discipline already used for
Face ID and gaze (backend/faceid.py, backend/workers/vision.py)."""
import math
from pathlib import Path

CONFIDENCE_THRESHOLD = 0.4
TRACK_DISTANCE = 0.35  # normalized centroid distance below which a detection reuses the previous track id


class ObjectDetector:
    """Wraps a local Ultralytics YOLO model. Detects the single highest-confidence object per
    frame and assigns it a persistent integer track id by nearest-centroid continuity -- a
    lightweight stand-in for a full multi-object tracker (SORT/ByteTrack), adequate for one
    object of interest on a desk-sized scene."""

    def __init__(self, model_path: str | Path):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"YOLO model not found at {path}. Run tools/download_yolo_model.py first.")
        from ultralytics import YOLO  # Imported lazily: heavy (torch) and only needed when a model is actually loaded.

        self._model = YOLO(str(path))
        self._next_track_id = 0
        self._last: dict | None = None

    def detect(self, frame) -> dict | None:
        """frame: an HxWx3 BGR array (as read by OpenCV). Returns the top detection as
        {"label", "confidence", "cx", "cy", "w", "h", "track_id"} in [0, 1] normalized
        coordinates, or None if nothing cleared the confidence threshold."""
        height, width = frame.shape[:2]
        results = self._model.predict(frame, verbose=False, conf=CONFIDENCE_THRESHOLD, max_det=1)
        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            self._last = None
            return None
        x1, y1, x2, y2 = (float(v) for v in boxes.xyxy[0].tolist())
        cx, cy = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
        label = results[0].names[int(boxes.cls[0])]
        confidence = float(boxes.conf[0])
        if self._last is not None and math.dist((cx, cy), (self._last["cx"], self._last["cy"])) <= TRACK_DISTANCE:
            track_id = self._last["track_id"]
        else:
            track_id = self._next_track_id
            self._next_track_id += 1
        detection = {"label": str(label), "confidence": round(confidence, 3), "cx": round(cx, 4),
            "cy": round(cy, 4), "w": round((x2 - x1) / width, 4), "h": round((y2 - y1) / height, 4), "track_id": track_id}
        self._last = detection
        return detection
