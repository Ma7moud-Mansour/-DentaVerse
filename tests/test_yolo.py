"""YOLO/ByteTrack integration, target continuity, mirrored overlay coordinates."""
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
from backend.yolo import ObjectDetector

MODEL_PATH = Path(__file__).resolve().parents[1]/'models/yolov8n.pt'


def test_missing_model_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        ObjectDetector(tmp_path/'missing.pt')


@pytest.mark.skipif(not MODEL_PATH.exists(), reason='YOLO model not downloaded')
def test_blank_frame_detects_nothing():
    pytest.importorskip('ultralytics')
    assert ObjectDetector(MODEL_PATH).detect(np.zeros((480,640,3),dtype=np.uint8)) is None


def result(ids=(7,), labels=('cup',), coords=((100,100,140,140),)):
    return SimpleNamespace(names=dict(enumerate(labels)), boxes=SimpleNamespace(id=np.array(ids),cls=np.arange(len(ids)),
        conf=np.array([.9]*len(ids)),xyxy=np.array(coords)))


def detector(r):
    d=object.__new__(ObjectDetector)
    d._target=None;d._misses=0
    d._model=SimpleNamespace(track=lambda frame,**kwargs:[r])
    return d


def test_byte_track_id_is_preserved_and_x_matches_mirrored_preview():
    d=detector(result())
    frame=np.zeros((480,640,3),dtype=np.uint8)
    a=d.detect(frame);b=d.detect(frame)
    assert a['track_id']==b['track_id']==7
    assert a['cx']==pytest.approx(1-120/640,abs=1e-4)


def test_person_is_not_used_as_a_prop():
    d=detector(result(labels=('person',)))
    assert d.detect(np.zeros((480,640,3),dtype=np.uint8)) is None


def test_detected_box_gets_an_aruco_angle_when_a_marker_is_inside_it():
    from test_aruco import marker_frame
    frame = marker_frame(angle_deg=90, canvas=640)
    # The box must be in (width=640, height=640) pixel space, matching the real frame; the result()
    # helper's coords are only used to build boxes.xyxy, independent of the actual frame contents.
    d = detector(result(coords=((140, 140, 340, 340),)))
    out = d.detect(frame)
    assert out['angle'] is not None and min(abs(out['angle'] - 90), 360 - abs(out['angle'] - 90)) < 5


def test_no_marker_in_box_leaves_angle_none():
    d = detector(result())
    assert d.detect(np.zeros((480, 640, 3), dtype=np.uint8))['angle'] is None


def test_read_angle_false_skips_aruco_detection(monkeypatch):
    from backend import aruco
    called = False
    def fail(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("aruco.detect_angle must not run when read_angle=False")
    monkeypatch.setattr(aruco, "detect_angle", fail)
    d = detector(result())
    out = d.detect(np.zeros((480, 640, 3), dtype=np.uint8), read_angle=False)
    assert out['angle'] is None and not called


def test_occluded_target_is_not_immediately_replaced_by_a_different_prop():
    d=detector(result())
    frame=np.zeros((480,640,3),dtype=np.uint8)
    assert d.detect(frame)['track_id']==7
    d._model.track=lambda frame,**kw:[result(ids=(8,))]
    for _ in range(5): assert d.detect(frame) is None
    assert d.detect(frame)['track_id']==8
