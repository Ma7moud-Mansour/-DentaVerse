"""Phase III: Bluetooth-linked learners, presence, context sensing, air drawing and quiz results."""
import time
from datetime import datetime

import pytest

import backend.engine as engine_module
from backend.airdraw import AirDraw
from backend.context import adaptation, content_for, time_context
from backend.engine import AWAY_AFTER, AUDIENCE_ON, FATIGUE_AFTER, Engine
from backend.protocol import Message
from backend.storage import Store, user_id_for
from test_hand_control import hand

PHONE = "A4:83:E7:12:34:56"
OTHER = "F0:99:B6:65:43:21"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def monotonic(self):
        return self.t

    @staticmethod
    def time():
        return time.time()


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(engine_module, "time", fake)
    return fake


@pytest.fixture
def engine():
    store = Store(":memory:")
    yield Engine(store)
    store.close()


def send(engine, kind, payload=None, source="ui"):
    payload = dict(payload or {})
    if source == "vision" and kind == "GESTURE_RECOGNIZED":
        payload.setdefault("epoch", engine.state["session"]["gesture_epoch"])
    return engine.apply(Message(source=source, type=kind, payload=payload, session_id=engine.state["session"]["id"]))


def discover(engine, *devices):
    rows = [{"id": a, "name": n, "kind": "classic", "paired": False, "rssi": -55, "category": "phone", "gatt": False} for a, n in devices]
    send(engine, "BLE_DEVICES", {"devices": rows}, "bluetooth")


def pose(engine, faces=None, hands=None, landmarks=None):
    payload = {"landmarks": landmarks or [], "hands": hands or [], "hand_tracking": True,
               "control_epoch": engine.state["session"]["gesture_epoch"]}
    if faces is not None:
        payload["faces"] = faces
    return send(engine, "POSE_FRAME", payload, "vision")


def open_hand_workbench(engine):
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    engine.worker_status("vision", True)
    pose(engine, hands=[hand()])
    send(engine, "set_mode", {"mode": "hand"})


# ---------------------------------------------------------------- Bluetooth identity

def test_linking_a_discovered_phone_creates_a_learner_and_signs_in(engine):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "Mahmoud's iPhone"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "  Mahmoud   Mansour ", "level": "experienced"})
    profile = engine.state["profile"]
    assert profile["id"] == user_id_for(PHONE) and profile["id"].startswith("DV-") and len(profile["id"]) == 9
    assert profile["name"] == "Mahmoud Mansour" and profile["level"] == "experienced"
    assert engine.state["identity_source"] == "bluetooth"
    assert engine.state["welcome"]["kind"] == "hello" and engine.state["welcome"]["device_name"] == "Mahmoud's iPhone"
    snap = engine.snapshot()
    assert snap["users"][0]["name"] == "Mahmoud Mansour" and "device" not in snap["profile"]
    assert "experienced" in snap["content"]["rule"] or snap["content"]["title"].startswith("Explore")


def test_rediscovering_a_linked_phone_identifies_its_learner(engine):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "Sara", "level": "beginner"})
    send(engine, "preview_profile", {"user_id": "DV-STUDENT-02"})
    assert engine.state["profile"]["id"] == "DV-STUDENT-02"
    discover(engine, (PHONE, "iPhone"), (OTHER, "Speaker"))
    assert engine.state["profile"]["name"] == "Sara"
    devices = engine.state["bluetooth"]["devices"]
    assert devices[0]["user"]["name"] == "Sara" and devices[1]["user"] is None


@pytest.mark.parametrize("payload", [
    {"device_id": OTHER, "name": "Ali", "level": "beginner"},
    {"device_id": PHONE, "name": "", "level": "beginner"},
    {"device_id": PHONE, "name": "x" * 41, "level": "beginner"},
    {"device_id": PHONE, "name": "Ali", "level": "expert"},
])
def test_invalid_links_are_rejected_without_changing_identity(engine, payload):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"))
    with pytest.raises(ValueError):
        send(engine, "bt_link", payload)
    assert engine.state["profile"]["id"] == "guest" and engine.store.users() == []


def test_active_learner_cannot_be_unlinked_but_others_can(engine):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"), (OTHER, "Galaxy"))
    send(engine, "bt_link", {"device_id": OTHER, "name": "Omar", "level": "beginner"})
    send(engine, "bt_link", {"device_id": PHONE, "name": "Mona", "level": "beginner"})
    with pytest.raises(ValueError):
        send(engine, "bt_unlink", {"user_id": user_id_for(PHONE)})
    send(engine, "bt_unlink", {"user_id": user_id_for(OTHER)})
    assert [u["name"] for u in engine.store.users()] == ["Mona"]


def test_phone_leaving_locks_and_returning_unlocks(engine):
    engine.worker_status("bluetooth", True)
    with pytest.raises(ValueError):
        send(engine, "bt_presence", {"enabled": True})  # nobody linked yet
    discover(engine, (PHONE, "iPhone"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "Mahmoud", "level": "beginner"})
    send(engine, "bt_presence", {"enabled": True})
    assert engine.worker_context()["presence_watch"] == [PHONE]
    send(engine, "BT_PRESENCE", {"watched": [PHONE], "present": []}, "bluetooth")
    assert engine.state["locked"]["user"] == "Mahmoud"
    assert engine.state["session"]["paused"] and engine.state["session"]["pause_reason"] == "away"
    assert any(b["kind"] == "locked" for b in engine.snapshot()["content"]["adapt"]["banners"])
    with pytest.raises(ValueError):
        send(engine, "resume")
    send(engine, "BT_PRESENCE", {"watched": [PHONE], "present": [PHONE]}, "bluetooth")
    assert engine.state["locked"] is None and not engine.state["session"]["paused"]
    assert engine.state["welcome"]["kind"] == "back"


def test_presence_signs_in_a_guest_when_one_linked_phone_is_near(engine):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "Nour", "level": "demonstrator"})
    send(engine, "preview_profile", {"user_id": "DV-STUDENT-01"})
    send(engine, "bt_presence", {"enabled": True})
    send(engine, "BT_PRESENCE", {"watched": [PHONE], "present": [PHONE]}, "bluetooth")
    assert engine.state["profile"]["name"] == "Nour" and engine.state["identity_source"] == "bluetooth"


def test_presence_reports_are_validated(engine):
    engine.worker_status("bluetooth", True)
    with pytest.raises(ValueError):
        send(engine, "BT_PRESENCE", {"watched": [PHONE], "present": [OTHER]}, "bluetooth")
    with pytest.raises(ValueError):
        send(engine, "BLE_DEVICES", {"devices": [{"id": PHONE, "name": "x", "rssi": 900}]}, "bluetooth")


# ---------------------------------------------------------------- camera context

def test_leaving_the_camera_pauses_and_returning_resumes(engine, clock):
    open_hand_workbench(engine)
    pose(engine, faces={"count": 1, "largest": .2}, hands=[hand()])
    clock.t += 1
    pose(engine, faces={"count": 1, "largest": .2}, hands=[hand()])
    assert engine.state["context"]["presence"] == "present"
    pose(engine, faces={"count": 0, "largest": 0})
    clock.t += AWAY_AFTER + .1
    pose(engine, faces={"count": 0, "largest": 0})
    s = engine.state["session"]
    assert engine.state["context"]["presence"] == "away" and s["paused"] and s["pause_reason"] == "away"
    assert "stepped away" in engine.snapshot()["content"]["recovery"]
    pose(engine, faces={"count": 1, "largest": .2}, hands=[hand()])
    clock.t += 1
    pose(engine, faces={"count": 1, "largest": .2}, hands=[hand()])
    assert engine.state["context"]["presence"] == "present" and not engine.state["session"]["paused"]
    assert engine.state["welcome"]["kind"] == "back"


def test_two_people_switch_to_presentation_mode_and_hide_private_notes(engine, clock):
    pose(engine, faces={"count": 2, "largest": .15})
    assert not engine.state["context"]["audience"]
    clock.t += AUDIENCE_ON + .1
    pose(engine, faces={"count": 2, "largest": .15})
    adapt = engine.snapshot()["content"]["adapt"]
    assert engine.state["context"]["audience"] and adapt["presentation"] and adapt["hide_private"] and adapt["scale"] > 1
    clock.t += 1
    pose(engine, faces={"count": 1, "largest": .15})
    clock.t += 3
    pose(engine, faces={"count": 1, "largest": .15})
    assert not engine.state["context"]["audience"]


def test_viewing_distance_scales_the_interface(engine, clock):
    pose(engine, faces={"count": 1, "largest": .3})
    c = engine.state["context"]
    assert c["zone"] == "near" and c["distance_cm"] < 55 and adaptation(engine.state)["scale"] == 1.0
    for _ in range(25):  # step back: the estimate follows smoothly
        clock.t += .1
        pose(engine, faces={"count": 1, "largest": .07})
    assert c["zone"] == "far" and c["distance_cm"] > 110
    content = engine.snapshot()["content"]
    assert content["adapt"]["scale"] == 1.35 and len(content["prompts"]) == 1
    assert any(b["kind"] == "distance" for b in content["adapt"]["banners"])


def test_frames_without_face_data_leave_context_untouched(engine):
    pose(engine)
    assert engine.state["context"]["sensing"] is False and engine.state["context"]["presence"] == "unknown"


def test_invalid_face_and_draw_payloads_are_rejected(engine):
    for bad in ({"faces": {"count": -1, "largest": 0}}, {"faces": {"count": 1, "largest": 2}},
                {"draw": {"phase": "flying", "trail": []}}, {"draw": {"phase": "drawing", "trail": [[0, 0, 0]]}}):
        with pytest.raises(ValueError):
            send(engine, "POSE_FRAME", {"landmarks": [], "hands": [], **bad}, "vision")


def test_sustained_mid_air_use_suggests_a_rest(engine, clock):
    open_hand_workbench(engine)
    for _ in range(int(FATIGUE_AFTER // 5) + 1):
        engine._track_fatigue(True, clock.t)
        clock.t += 5
    engine._track_fatigue(True, clock.t)
    assert engine.state["context"]["fatigue"]
    assert any(b["kind"] == "fatigue" for b in engine.snapshot()["content"]["adapt"]["banners"])
    send(engine, "dismiss_fatigue", {"rest": True})
    assert not engine.state["context"]["fatigue"] and engine.state["session"]["paused"]


def test_vision_disconnect_clears_sensed_context(engine, clock):
    engine.worker_status("vision", True)
    pose(engine, faces={"count": 2, "largest": .2})
    engine.worker_status("vision", False)
    assert engine.state["context"]["sensing"] is False and engine.state["context"]["people"] == 0


# ---------------------------------------------------------------- air drawing

def draw(engine, name, score=0.62, **extra):
    return send(engine, "GESTURE_RECOGNIZED", {"kind": "air_draw", "name": name, "score": score, "method": "DollarPy",
                                               "template_origin": "authored_reference", **extra}, "vision")


def test_air_drawn_circle_v_and_z_apply_their_commands(engine):
    open_hand_workbench(engine)
    draw(engine, "circle")
    assert engine.state["session"]["layer"] == "enamel"
    assert engine.state["last_gesture"]["effect"] == "Layer → Enamel"
    draw(engine, "circle")
    assert engine.state["session"]["layer"] == "dentin"
    draw(engine, "V")
    assert "Dentin" in engine.state["narration"]["text"]
    send(engine, "narrate_done")
    assert engine.state["narration"] is None
    send(engine, "tool", {"tool": "mirror"})
    draw(engine, "V")
    assert "mirror_placed" in engine.state["session"]["checkpoints"]
    draw(engine, "Z")
    assert engine.state["session"]["paused"]


def test_air_drawing_rejects_weak_unknown_or_inactive_shapes(engine):
    open_hand_workbench(engine)
    for payload in ({"name": "circle", "score": AirDraw.THRESHOLD - .01}, {"name": "triangle"},
                    {"name": "circle", "template_origin": "invented"}):
        with pytest.raises(ValueError):
            draw(engine, **{"name": "circle", **payload})
    send(engine, "set_mode", {"mode": "manual"})
    with pytest.raises(ValueError):
        draw(engine, "circle")
    assert engine.state["session"]["layer"] == "surface"


def test_worker_context_enables_air_drawing_only_on_an_active_specimen(engine):
    assert engine.worker_context()["air_draw"] is False
    open_hand_workbench(engine)
    assert engine.worker_context()["air_draw"] is True
    send(engine, "pause")
    assert engine.worker_context()["air_draw"] is False


def test_teaching_commands_need_the_camera_and_a_known_shape(engine):
    with pytest.raises(ValueError):
        send(engine, "draw_record", {"name": "circle"})
    engine.worker_status("vision", True)
    with pytest.raises(ValueError):
        send(engine, "draw_record", {"name": "star"})
    send(engine, "draw_record", {"name": "Z"})
    send(engine, "VISION_STATUS", {"draw_counts": {"Z": 1}}, "vision")
    assert engine.state["vision"]["draw_counts"] == {"Z": 1}


# ---------------------------------------------------------------- quiz and content

def test_quiz_results_need_an_identity_and_feed_the_leaderboard(engine):
    with pytest.raises(ValueError):
        send(engine, "quiz_submit", {"score": 5, "total": 8, "seconds": 40})
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"), (OTHER, "Galaxy"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "Fast", "level": "experienced"})
    send(engine, "quiz_submit", {"score": 7, "total": 8, "seconds": 90})
    send(engine, "quiz_submit", {"score": 7, "total": 8, "seconds": 60})
    send(engine, "bt_link", {"device_id": OTHER, "name": "Perfect", "level": "beginner"})
    send(engine, "quiz_submit", {"score": 8, "total": 8, "seconds": 120})
    board = engine.snapshot()["leaderboard"]
    assert [(r["name"], r["score"], r["seconds"]) for r in board] == [("Perfect", 8, 120.0), ("Fast", 7, 60.0)]
    for bad in ({"score": 9, "total": 8, "seconds": 1}, {"score": 1, "total": 0, "seconds": 1}, {"score": 1, "total": 8, "seconds": -1}):
        with pytest.raises(ValueError):
            send(engine, "quiz_submit", bad)


@pytest.mark.parametrize("hour,period,theme", [(8, "morning", "light"), (14, "afternoon", "light"),
                                                (19, "evening", "light"), (23, "night", "dark"), (3, "night", "dark")])
def test_time_of_day_changes_greeting_and_theme(hour, period, theme):
    when = time_context(datetime(2026, 11, 27, hour))
    assert when["period"] == period and when["theme"] == theme


def test_content_depth_greeting_and_quiz_follow_the_learner(engine):
    beginner = content_for(engine.state, datetime(2026, 11, 27, 9))
    assert beginner["greeting"] == "Good morning" and beginner["quiz"]["hints"] is True
    send(engine, "preview_profile", {"user_id": "DV-STUDENT-02"})
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    send(engine, "layer", {"layer": "enamel"})
    experienced = content_for(engine.state, datetime(2026, 11, 27, 22))
    assert experienced["greeting"].startswith("Working late, Experienced")
    assert "ameloblasts" in experienced["layer_text"] and experienced["quiz"]["seconds"] == 20
    assert "night" in experienced["rule"]


def test_quiz_is_a_valid_screen(engine):
    send(engine, "navigate", {"screen": "quiz"})
    assert engine.state["session"]["screen"] == "quiz"


# ---------------------------------------------------------------- Bluetooth worker helpers

def test_addresses_are_normalized_from_every_windows_form():
    from backend.workers.bluetooth import normalize_address
    assert normalize_address(0xA483E7123456) == "A4:83:E7:12:34:56"
    assert normalize_address("a4:83:e7:12:34:56") == "A4:83:E7:12:34:56"
    assert normalize_address("a483e7123456") == "A4:83:E7:12:34:56"
    for bad in (None, "", "00:00:00:00:00:00", "12:34", -1, 1 << 48, 3.5):
        assert normalize_address(bad) is None


def test_placeholder_signal_values_are_ignored():
    from backend.workers.bluetooth import valid_rssi
    assert valid_rssi(-51) == -51
    for placeholder in (0, -1, None, True, -127, 5):
        assert valid_rssi(placeholder) is None


def test_discovery_rows_merge_and_put_phones_first():
    from backend.workers.bluetooth import merge_devices
    classic = [{"id": PHONE, "name": "Sara's iPhone", "kind": "classic", "paired": True, "rssi": None, "category": "phone", "gatt": False},
               {"id": "11:22:33:44:55:66", "name": "Speaker", "kind": "classic", "paired": False, "rssi": -40, "category": "audio", "gatt": False}]
    ble = [{"id": PHONE, "name": "", "kind": "ble", "paired": False, "rssi": -60, "category": "other", "gatt": False},
           {"id": OTHER, "name": "", "kind": "ble", "paired": False, "rssi": -30, "category": "other", "gatt": False},
           {"id": "77:88:99:AA:BB:CC", "name": "", "kind": "ble", "paired": False, "rssi": -80, "category": "other", "gatt": True}]
    rows = merge_devices(classic, ble)
    assert [r["id"] for r in rows] == ["77:88:99:AA:BB:CC", PHONE, "11:22:33:44:55:66"]  # unnamed non-GATT rows dropped
    phone = rows[1]
    assert phone["name"] == "Sara's iPhone" and phone["rssi"] == -60 and phone["paired"]


def test_device_class_maps_to_a_category():
    from backend.workers.bluetooth import category_for
    assert [category_for(v) for v in (1, 2, 4, 7, 0, None, "2")] == ["computer", "phone", "audio", "wearable", "other", "other", "other"]


def test_device_rows_reflect_linking_and_unlinking_immediately(engine):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"), (OTHER, "Galaxy"))
    send(engine, "bt_link", {"device_id": OTHER, "name": "Omar", "level": "beginner"})
    assert engine.state["bluetooth"]["devices"][1]["user"]["name"] == "Omar"
    send(engine, "bt_link", {"device_id": PHONE, "name": "Mona", "level": "beginner"})
    send(engine, "bt_unlink", {"user_id": user_id_for(OTHER)})
    assert engine.state["bluetooth"]["devices"][1]["user"] is None
