"""P4-ARUCO: turning a tracked physical prop rotates the specimen, the same way a hand
pinch-rotate does, using the prop's ArUco heading (backend/aruco.py) rather than its position.
"""
import pytest

from backend.engine import Engine
from backend.storage import Store
from test_phase3 import send  # noqa: F401
from test_faceid import camera_on  # noqa: F401


@pytest.fixture
def engine(tmp_path):
    store = Store(":memory:")
    engine = Engine(store, object_templates=tmp_path / "object-gestures.json")
    camera_on(engine)
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    yield engine
    store.close()


def box(angle, cx=0.5, cy=0.5, track_id=0, label="cup"):
    return {"label": label, "confidence": 0.9, "cx": cx, "cy": cy, "w": 0.1, "h": 0.1, "track_id": track_id, "angle": angle}


def frame(engine, obj=None):
    payload = {"landmarks": [], "hands": [], "hand_tracking": True, "control_epoch": engine.state["session"]["gesture_epoch"]}
    if obj is not None:
        payload["object"] = obj
    return send(engine, "POSE_FRAME", payload, "vision")


def test_object_mode_requires_a_loaded_object_detector(engine):
    with pytest.raises(ValueError, match="YOLO object detector"):
        send(engine, "set_mode", {"mode": "object"})
    frame(engine, box(0))  # Establishes object_sensing (any object payload, even None angle, counts).
    send(engine, "set_mode", {"mode": "object"})
    assert engine.state["session"]["mode"] == "object"


def test_turning_the_prop_rotates_the_specimen(engine):
    frame(engine, box(0))
    send(engine, "set_mode", {"mode": "object"})
    before = engine.state["session"]["rotation"]["yaw"]
    frame(engine, box(0))
    frame(engine, box(30))
    assert engine.state["session"]["rotation"]["yaw"] == pytest.approx(before + 30, abs=0.01)
    assert engine.state["object_rotate"]["phase"] == "active"


def test_wrap_around_takes_the_short_path(tmp_path):
    store = Store(":memory:")
    engine = Engine(store, object_templates=tmp_path / "wrap.json")
    camera_on(engine)
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    frame(engine, box(350))
    send(engine, "set_mode", {"mode": "object"})
    before = engine.state["session"]["rotation"]["yaw"]
    frame(engine, box(350))
    frame(engine, box(10))  # 350 -> 10 is a +20 degree turn through the wrap, not -340.
    assert engine.state["session"]["rotation"]["yaw"] == pytest.approx(before + 20, abs=0.01)
    store.close()


def test_no_marker_in_view_waits_and_resumes_cleanly(engine):
    frame(engine, box(0))
    send(engine, "set_mode", {"mode": "object"})
    frame(engine, box(0))
    frame(engine, {"label": "cup", "confidence": 0.9, "cx": 0.5, "cy": 0.5, "w": 0.1, "h": 0.1, "track_id": 0, "angle": None})
    assert engine.state["object_rotate"]["phase"] == "waiting"
    before = engine.state["session"]["rotation"]["yaw"]
    frame(engine, box(0))
    frame(engine, box(15))
    # The angle reference resets while the marker is lost, so the next sighting starts a fresh
    # delta from itself rather than jumping by whatever happened while it was gone.
    assert engine.state["session"]["rotation"]["yaw"] == pytest.approx(before + 15, abs=0.01)


def test_switching_away_from_object_mode_resets_status(engine):
    frame(engine, box(0))
    send(engine, "set_mode", {"mode": "object"})
    frame(engine, box(30))
    send(engine, "set_mode", {"mode": "manual"})
    frame(engine, box(60))
    assert engine.state["object_rotate"]["phase"] == "off"


def test_an_in_progress_dollar_one_capture_blocks_rotation(engine):
    frame(engine, box(0))
    send(engine, "set_mode", {"mode": "object"})
    frame(engine, box(0))
    send(engine, "object_capture_start", {})
    frame(engine, box(45))
    assert engine.state["object_rotate"]["phase"] == "waiting"
