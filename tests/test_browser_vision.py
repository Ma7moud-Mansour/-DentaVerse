"""EXTRA-AR-BRIDGE-01: the browser-camera bridge sends only raw hand-landmark detections (no
image). This proves the untouched backend.hands.HandTracker + Hub.dispatch pipeline reacts to
those browser-sourced detections exactly as it does to the local camera worker's, using the same
synthetic fixture tests/test_hand_control.py already relies on -- not a live camera or a real
person, per AGENTS.md's distinction between synthetic sensor events and live camera evidence."""
import json
import time
from pathlib import Path

import pytest

from backend.app import Hub
from backend.browser_vision import validate_browser_detections
from backend.engine import Engine
from backend.hands import HandTracker
from backend.protocol import Message
from backend.storage import Store
from tools.bimanual_replay import _detection, _open_detection

SIGNALS = json.loads(Path("tests/fixtures/hand-signals-synthetic.json").read_text())


def raw(pose):
    return [{"handedness": h["handedness"], "score": h["score"], "landmarks": h["landmarks"]} for h in SIGNALS[pose]]


@pytest.fixture
def hub(tmp_path):
    store = Store(tmp_path / "browser_vision.db")
    value = Hub(Engine(store))
    value.engine.state["session"].update(mode="hand", screen="workbench", isolated=True, selected_tooth=16)
    yield value
    store.close()


def test_validate_browser_detections_accepts_the_real_fixture_shape():
    detections = validate_browser_detections(raw("fist"))
    assert len(detections) == 2
    assert {d["handedness"] for d in detections} == {"left", "right"}
    assert all(len(d["landmarks"]) == 21 for d in detections)
    assert all(d["world"] is None for d in detections)


@pytest.mark.parametrize("bad", [
    "not a list",
    [{"handedness": "left"}],
    [{"handedness": "both", "score": 0.9, "landmarks": [{"x": 0, "y": 0, "z": 0}] * 21}],
    [{"handedness": "left", "score": 2.0, "landmarks": [{"x": 0, "y": 0, "z": 0}] * 21}],
    [{"handedness": "left", "score": 0.9, "landmarks": [{"x": 0, "y": 0, "z": 0}] * 20}],
    [{"handedness": "left", "score": 0.9, "landmarks": [{"x": float("nan"), "y": 0, "z": 0}] * 21}],
    [{"handedness": "left", "score": 0.9, "landmarks": [{"x": 0, "y": 0, "z": 0}] * 21}] * 3,
])
def test_validate_browser_detections_rejects_malformed_input(bad):
    with pytest.raises(ValueError):
        validate_browser_detections(bad)


async def test_browser_sourced_detections_drive_the_real_hand_pipeline_end_to_end(hub):
    """A simulated browser bridge: raw landmarks -> validate -> HandTracker.update -> POSE_FRAME
    -> Hub.dispatch, exactly as backend/app.py's /ws/camera endpoint wires it. Uses the same
    synthetic two-hand detection builder as tools/bimanual_replay.py's deterministic study, so a
    left-hand fist translating sideways is known to produce real rotation through this pipeline."""
    engine = hub.engine
    session = engine.state["session"]
    session.update(tool="mirror", virtual_hand=False)  # Sideways motion turns the tooth only in this mode.
    tracker = HandTracker()
    now = time.monotonic()

    def send(detections, dt=1 / 15):
        nonlocal now
        now += dt
        browser_detections = validate_browser_detections(
            [{"handedness": d["handedness"], "score": d["score"], "landmarks": d["landmarks"]} for d in detections])
        hands = tracker.update(browser_detections, now, 4 / 3)
        message = Message(source="vision", type="POSE_FRAME", session_id=session["id"],
            payload={"hands": hands, "hand_tracking": True, "control_epoch": session["gesture_epoch"], "landmarks": []})
        return hub.dispatch(message)

    engine.worker_status("vision", True)
    for _ in range(6):
        assert (await send([_open_detection("left"), _open_detection("right")]))["status"] in {"preview", "context"}
    before_yaw = session["rotation"]["yaw"]
    cx = 0.32
    for _ in range(10):
        cx += 0.02
        await send([_detection("left", cx), _detection("right", 0.68)])
    assert session["rotation"]["yaw"] != before_yaw


def test_starting_the_bridge_marks_the_vision_worker_connected_like_a_local_camera(hub):
    assert hub.engine.state["workers"]["vision"] is False
    hub.engine.worker_status("vision", True)
    assert hub.engine.state["workers"]["vision"] is True
    assert hub.engine.state["services"]["vision"]["status"] == "running"
    hub.engine.worker_status("vision", False)
    assert hub.engine.state["workers"]["vision"] is False
