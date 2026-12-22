"""Phase IV P4-04/P4-05: detected-object state (YOLO) and $1 action recognition reused on an
object's trajectory, the same DollarPy recognizer already used for the wrist (backend/gestures.py).
"""
import pytest

import backend.engine as engine_module
from backend.engine import Engine
from backend.storage import Store
from test_phase3 import Clock, send  # noqa: F401 (Clock is reused below)


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(engine_module, "time", fake)
    return fake


@pytest.fixture
def engine(tmp_path):
    store = Store(":memory:")
    engine = Engine(store, object_templates=tmp_path / "object-gestures.json")
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    yield engine
    store.close()


def frame(engine, obj=None):
    payload = {"landmarks": [], "hands": [], "hand_tracking": True, "control_epoch": engine.state["session"]["gesture_epoch"]}
    if obj is not None:
        payload["object"] = obj
    return send(engine, "POSE_FRAME", payload, "vision")


def box(cx, cy, track_id=0, label="cup"):
    return {"label": label, "confidence": 0.9, "cx": cx, "cy": cy, "w": 0.1, "h": 0.1, "track_id": track_id}


def test_detected_object_is_stored_under_its_own_state_key(engine):
    assert engine.state["object"] is None
    frame(engine, box(0.5, 0.5))
    assert engine.state["object"]["label"] == "cup"
    assert engine.state["object"]["track_id"] == 0


def test_invalid_object_payload_is_rejected(engine):
    with pytest.raises(ValueError):
        frame(engine, {"label": "cup", "confidence": 0.9, "cx": 0.5, "cy": 0.5, "w": 0.1, "h": 0.1, "track_id": "not-an-int"})


def _trace_v_shape(engine, track_id=0):
    """A real synthetic 'V' template, in the object's normalized [0, 1] coordinate space."""
    xs = [0.2 + i * 0.01 for i in range(15)] + [0.35 + i * 0.01 for i in range(15)]
    ys = [0.2 + i * 0.03 for i in range(15)] + [0.65 - i * 0.03 for i in range(15)]
    for x, y in zip(xs, ys):
        frame(engine, box(x, y, track_id))


def test_object_capture_start_requires_a_currently_tracked_object(engine):
    with pytest.raises(ValueError):
        send(engine, "object_capture_start", {})


def test_recording_and_teaching_an_object_template_then_recognizing_it(engine):
    frame(engine, box(0.2, 0.2))
    send(engine, "object_template_record", {"name": "V"})
    _trace_v_shape(engine)
    send(engine, "object_capture_stop", {})
    assert engine.state["last_gesture"]["name"] == "V"
    assert engine.state["last_gesture"]["source"] == "object"

    frame(engine, box(0.2, 0.2))
    send(engine, "object_capture_start", {})
    _trace_v_shape(engine)
    send(engine, "object_capture_stop", {})
    assert engine.state["last_gesture"]["accepted"] is True
    assert engine.state["last_gesture"]["name"] == "V"
    assert engine.state["last_gesture"]["source"] == "object"


def test_object_capture_cancel_discards_the_path_without_a_result(engine):
    frame(engine, box(0.2, 0.2))
    send(engine, "object_capture_start", {})
    _trace_v_shape(engine)
    send(engine, "object_capture_cancel", {})
    assert engine.state["last_gesture"] is None


def test_switching_tracked_object_mid_capture_discards_the_path(engine):
    frame(engine, box(0.2, 0.2, track_id=0))
    send(engine, "object_capture_start", {})
    frame(engine, box(0.2, 0.2, track_id=1))  # a different object now in view
    with pytest.raises(ValueError):
        send(engine, "object_capture_stop", {})
