"""Engine-level wiring for Face ID enroll/login, emotion and gaze -- synthetic POSE_FRAME frames."""
import pytest

from backend.engine import Engine
from backend.protocol import Message
from backend.storage import Store


def face_landmarks(nose_x=0.5):
    points = [{"x": 0.5, "y": 0.5, "z": 0.0} for _ in range(478)]
    preset = {33: {"x": 0.35, "y": 0.45, "z": 0.0}, 263: {"x": 0.65, "y": 0.45, "z": 0.0},
              1: {"x": nose_x, "y": 0.55, "z": -0.05}, 152: {"x": 0.5, "y": 0.75, "z": 0.0},
              10: {"x": 0.5, "y": 0.25, "z": 0.0}, 61: {"x": 0.42, "y": 0.65, "z": 0.0}, 291: {"x": 0.58, "y": 0.65, "z": 0.0},
              133: {"x": 0.40, "y": 0.45, "z": 0.0}, 362: {"x": 0.60, "y": 0.45, "z": 0.0},
              159: {"x": 0.375, "y": 0.44, "z": 0.0}, 145: {"x": 0.375, "y": 0.46, "z": 0.0},
              386: {"x": 0.625, "y": 0.44, "z": 0.0}, 374: {"x": 0.625, "y": 0.46, "z": 0.0}}
    for i in (468, 469, 470, 471):
        preset[i] = {"x": 0.375, "y": 0.45, "z": 0.0}
    for i in (473, 474, 475, 476):
        preset[i] = {"x": 0.625, "y": 0.45, "z": 0.0}
    for i, p in preset.items():
        points[i] = p
    return points


@pytest.fixture
def engine():
    store = Store(":memory:")
    yield Engine(store)
    store.close()


def send(engine, kind, payload=None, source="ui", **kwargs):
    return engine.apply(Message(source=source, type=kind, payload=payload or {}, session_id=engine.state["session"]["id"], **kwargs))


def link_learner(engine, device="AA:BB:CC:DD:EE:01", name="Nour", level="beginner"):
    send(engine, "ble_scan", {}, source="vision") if False else None  # no-op: devices come from the bluetooth worker in production
    engine.state["bluetooth"]["devices"].append({"id": device, "name": "Phone", "kind": "classic", "user": None})
    send(engine, "bt_link", {"device_id": device, "name": name, "level": level})
    return engine.state["profile"]["id"]


def test_face_enroll_requires_identified_learner_and_running_camera(engine):
    with pytest.raises(ValueError):
        send(engine, "face_enroll")
    link_learner(engine)
    with pytest.raises(ValueError):
        send(engine, "face_enroll")  # camera not started
    engine.state["workers"]["vision"] = True
    send(engine, "face_enroll")
    assert engine.state["face"]["pending_enroll"] is True


def test_face_enroll_then_login_identifies_the_learner_bluetooth_still_works(engine):
    user_id = link_learner(engine)
    engine.state["workers"]["vision"] = True
    send(engine, "face_enroll")
    send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(), "blendshapes": {}}}, source="vision")
    assert user_id in engine.state["face"]["enrolled_ids"]
    send(engine, "sign_out", {"confirm": True})
    assert engine.state["profile"]["id"] == "guest"
    send(engine, "face_login")
    send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(), "blendshapes": {}}}, source="vision")
    assert engine.state["profile"]["id"] == user_id
    assert engine.state["identity_source"] == "face"
    # Bluetooth keeps working normally alongside Face ID.
    send(engine, "sign_out", {"confirm": True})
    engine.state["bluetooth"]["devices"][0]["user"] = None
    send(engine, "bt_link", {"device_id": "AA:BB:CC:DD:EE:01", "name": "Nour", "level": "beginner"})
    assert engine.state["profile"]["id"] == user_id
    assert engine.state["identity_source"] == "bluetooth"


def test_face_login_without_match_reports_an_error_not_a_crash(engine):
    link_learner(engine)
    engine.state["workers"]["vision"] = True
    send(engine, "face_enroll")
    send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(), "blendshapes": {}}}, source="vision")
    send(engine, "sign_out", {"confirm": True})
    send(engine, "face_login")
    send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(nose_x=0.9), "blendshapes": {}}}, source="vision")
    assert engine.state["profile"]["id"] == "guest"
    assert engine.state["face"]["login_error"]


def test_face_forget_removes_enrollment(engine):
    user_id = link_learner(engine)
    engine.state["workers"]["vision"] = True
    send(engine, "face_enroll")
    send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(), "blendshapes": {}}}, source="vision")
    assert user_id in engine.state["face"]["enrolled_ids"]
    send(engine, "face_forget")
    assert user_id not in engine.state["face"]["enrolled_ids"]


def test_emotion_and_gaze_update_from_pose_frames(engine):
    link_learner(engine)
    engine.state["workers"]["vision"] = True
    smile = {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9}
    for _ in range(5):
        send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(), "blendshapes": smile}}, source="vision")
    assert engine.state["face"]["emotion"]["label"] == "happy"
    assert engine.state["face"]["gaze"] is not None


def test_enrollment_persists_across_engine_restart_same_store():
    store = Store(":memory:")
    try:
        engine = Engine(store)
        user_id = link_learner(engine)
        engine.state["workers"]["vision"] = True
        send(engine, "face_enroll")
        send(engine, "POSE_FRAME", {"landmarks": [], "face": {"landmarks": face_landmarks(), "blendshapes": {}}}, source="vision")
        assert user_id in engine.state["face"]["enrolled_ids"]
        restarted = Engine(store)
        assert user_id in restarted.state["face"]["enrolled_ids"]
    finally:
        store.close()
