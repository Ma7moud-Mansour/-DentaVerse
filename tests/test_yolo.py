"""Phase IV P4-04: YOLO object detection/tracking wrapper (backend/yolo.py)."""
from pathlib import Path

import numpy as np
import pytest

from backend.yolo import ObjectDetector

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "yolov8n.pt"


def test_missing_model_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        ObjectDetector(tmp_path / "no-such-model.pt")


@pytest.mark.skipif(not MODEL_PATH.exists(), reason="run tools/download_yolo_model.py first")
def test_blank_frame_detects_nothing():
    """Smoke test: the real model loads and runs end to end; a blank frame has no object in it."""
    detector = ObjectDetector(MODEL_PATH)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    assert detector.detect(frame) is None


class _FakeBoxes:
    def __init__(self, xyxy, cls, conf):
        self.xyxy = [np.array(xyxy, dtype=float)]
        self.cls = [cls]
        self.conf = [conf]

    def __len__(self):
        return 1


class _FakeResult:
    def __init__(self, box, label):
        self.boxes = box
        self.names = {0: label}


def _unloaded_detector():
    """Bypasses __init__ (and the real model load) to unit-test the track-id continuity logic in isolation."""
    detector = object.__new__(ObjectDetector)
    detector._next_track_id = 0
    detector._last = None
    return detector


def test_nearby_detections_across_frames_keep_the_same_track_id():
    detector = _unloaded_detector()
    detector._model = type("M", (), {"predict": lambda self, frame, **kw: [_FakeResult(_FakeBoxes([100, 100, 140, 140], 0, 0.9), "cup")]})()
    first = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))
    detector._model.predict = lambda frame, **kw: [_FakeResult(_FakeBoxes([104, 104, 144, 144], 0, 0.9), "cup")]
    second = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))
    assert first["track_id"] == second["track_id"]


def test_a_detection_far_from_the_last_one_gets_a_new_track_id():
    detector = _unloaded_detector()
    detector._model = type("M", (), {"predict": lambda self, frame, **kw: [_FakeResult(_FakeBoxes([0, 0, 40, 40], 0, 0.9), "cup")]})()
    first = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))
    detector._model.predict = lambda frame, **kw: [_FakeResult(_FakeBoxes([600, 440, 640, 480], 0, 0.9), "cup")]
    second = detector.detect(np.zeros((480, 640, 3), dtype=np.uint8))
    assert first["track_id"] != second["track_id"]
