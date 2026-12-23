"""Local YOLOv8 + ByteTrack; publish a stable, mirrored object target for AR and $1."""
from pathlib import Path

from backend import aruco

CONFIDENCE_THRESHOLD = 0.4


class ObjectDetector:
    def __init__(self, model_path: str | Path):
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f'YOLO model not found at {path}. Run tools/download_yolo_model.py first.')
        from ultralytics import YOLO
        self._model = YOLO(str(path))
        self._target = None
        self._misses = 0

    def detect(self, frame, read_angle: bool = True):
        height, width = frame.shape[:2]
        result = self._model.track(frame, persist=True, tracker='bytetrack.yaml', verbose=False,
                                   conf=CONFIDENCE_THRESHOLD, max_det=20)[0]
        boxes = result.boxes
        if boxes is None or boxes.id is None:
            self._misses += 1
            if self._misses >= 5:
                self._target = None
            return None
        choices = []
        for i, raw_id in enumerate(boxes.id.tolist()):
            label = str(result.names[int(boxes.cls[i])])
            if label == 'person':
                continue
            x1, y1, x2, y2 = (float(v) for v in boxes.xyxy[i].tolist())
            choices.append(({'label': label, 'confidence': round(float(boxes.conf[i]), 3),
                            'cx': round(1-(x1+x2)/2/width, 4), 'cy': round((y1+y2)/2/height, 4),
                            'w': round((x2-x1)/width, 4), 'h': round((y2-y1)/height, 4), 'track_id': int(raw_id)},
                            (x1, y1, x2, y2)))
        if not choices:
            self._misses += 1
            if self._misses >= 5:
                self._target = None
            return None
        current, box = next(((c, b) for c, b in choices if c['track_id'] == self._target), (None, None))
        if current is None and self._target is not None and self._misses < 5:
            self._misses += 1
            return None
        if current is None:
            current, box = max(choices, key=lambda pair: pair[0]['confidence'])
        self._target, self._misses = current['track_id'], 0
        current['angle'] = aruco.detect_angle(frame, box) if read_angle else None
        return current
