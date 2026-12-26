"""Phone-gated sign-in, in-app pairing reports, the hand pointer zone and laptop narration."""
import pytest

from backend.engine import Engine
from backend.protocol import Message
from backend.speech import MAX_CHARS, clean_text
from backend.storage import Store, user_id_for
from backend.workers.bluetooth import apple_nearby, merge_devices, remember
from test_hand_control import hand

PHONE = "A4:83:E7:12:34:56"
OTHER = "F0:99:B6:65:43:21"


@pytest.fixture
def store():
    value = Store(":memory:")
    yield value
    value.close()


@pytest.fixture
def engine(store):
    return Engine(store, phone_gate=True)


def send(engine, kind, payload=None, source="ui"):
    return engine.apply(Message(source=source, type=kind, payload=dict(payload or {}), session_id=engine.state["session"]["id"]))


def discover(engine, *devices, rssi=-55, paired=True):
    rows = [{"id": a, "name": n, "kind": "classic", "paired": paired, "rssi": rssi, "category": "phone", "gatt": False} for a, n in devices]
    send(engine, "BLE_DEVICES", {"devices": rows}, "bluetooth")


def link(engine, address, name, level="beginner"):
    discover(engine, (address, f"{name}'s iPhone"))
    send(engine, "bt_link", {"device_id": address, "name": name, "level": level})


def presence(engine, present, watched=None):
    send(engine, "BT_PRESENCE", {"watched": watched or [PHONE, OTHER], "present": present}, "bluetooth")


# ---------------------------------------------------------------- phone gate

def test_gate_setting_comes_from_the_environment(store, monkeypatch):
    monkeypatch.setenv("DENTAVERSE_PHONE_GATE", "0")
    assert Engine(store).state["gate"]["enabled"] is False
    monkeypatch.setenv("DENTAVERSE_PHONE_GATE", "1")
    assert Engine(store).state["gate"]["enabled"] is True


def test_linking_with_the_gate_watches_the_phone_so_leaving_locks(engine):
    engine.worker_status("bluetooth", True)
    link(engine, PHONE, "Mahmoud")
    assert engine.state["identity_source"] == "bluetooth"
    assert engine.state["bluetooth"]["presence"]["enabled"]
    assert engine.worker_context()["presence_watch"] == [PHONE]
    presence(engine, [], [PHONE])
    assert engine.state["locked"]["user"] == "Mahmoud"


def test_bluetooth_starting_with_linked_learners_turns_presence_on(store):
    first = Engine(store, phone_gate=True)
    first.worker_status("bluetooth", True)
    link(first, PHONE, "Sara")
    later = Engine(store, phone_gate=True)  # The next day: a fresh coordinator.
    assert not later.state["bluetooth"]["presence"]["enabled"]
    later.worker_status("bluetooth", True)
    assert later.state["bluetooth"]["presence"]["enabled"]
    presence(later, [PHONE], [PHONE])
    assert later.state["profile"]["name"] == "Sara" and later.state["identity_source"] == "bluetooth"
    assert later.state["welcome"]["kind"] == "hello"


def test_without_the_gate_presence_stays_opt_in(store):
    engine = Engine(store, phone_gate=False)
    engine.worker_status("bluetooth", True)
    link(engine, PHONE, "Omar")
    assert not engine.state["bluetooth"]["presence"]["enabled"]


def test_restored_workspace_signs_in_when_its_own_phone_answers(store):
    first = Engine(store, phone_gate=True)
    first.worker_status("bluetooth", True)
    link(first, OTHER, "Nour")
    link(first, PHONE, "Ali")
    send(first, "select_tooth", {"tooth": 16})
    later = Engine(store, phone_gate=True)
    assert later.state["identity_source"] == "restored_session" and later.state["profile"]["name"] == "Ali"
    later.worker_status("bluetooth", True)
    # Both phones near: the restored learner's own phone wins and keeps the restored work.
    presence(later, [PHONE, OTHER])
    assert later.state["profile"]["name"] == "Ali" and later.state["identity_source"] == "bluetooth"
    assert later.state["session"]["selected_tooth"] == "molar_16"


def test_several_phones_near_wait_for_the_learner_to_choose(engine):
    engine.worker_status("bluetooth", True)
    link(engine, PHONE, "Ali")
    link(engine, OTHER, "Nour")
    send(engine, "sign_out", {"confirm": True})
    presence(engine, [])  # Both leave once, so neither is held back by the sign-out.
    presence(engine, [PHONE, OTHER])
    assert engine.state["profile"]["id"] == "guest"
    with pytest.raises(ValueError):
        send(engine, "bt_choose", {"user_id": "DV-STUDENT-01"})
    send(engine, "bt_choose", {"user_id": user_id_for(OTHER)})
    assert engine.state["profile"]["name"] == "Nour" and engine.state["identity_source"] == "bluetooth"
    with pytest.raises(ValueError):
        send(engine, "bt_choose", {"user_id": user_id_for(PHONE)})  # Sign out first.


def test_sign_out_holds_the_phone_back_until_it_leaves(engine):
    engine.worker_status("bluetooth", True)
    link(engine, PHONE, "Ali")
    with pytest.raises(ValueError):
        send(engine, "sign_out")
    send(engine, "sign_out", {"confirm": True})
    assert engine.state["profile"]["id"] == "guest" and engine.state["identity_source"] == "signed_out"
    presence(engine, [PHONE], [PHONE])
    assert engine.state["profile"]["id"] == "guest"  # Still on the desk: no instant re-login.
    discover(engine, (PHONE, "Ali's iPhone"))
    assert engine.state["profile"]["id"] == "guest"
    presence(engine, [], [PHONE])
    presence(engine, [PHONE], [PHONE])
    assert engine.state["profile"]["name"] == "Ali"


def test_discovery_signs_in_only_with_a_live_signal(engine):
    engine.worker_status("bluetooth", True)
    link(engine, PHONE, "Ali")
    send(engine, "sign_out", {"confirm": True})
    presence(engine, [], [PHONE])
    discover(engine, (PHONE, "Ali's iPhone"), rssi=None)  # Listed only because Windows paired it once.
    assert engine.state["profile"]["id"] == "guest"
    discover(engine, (PHONE, "Ali's iPhone"), rssi=-60)
    assert engine.state["profile"]["name"] == "Ali"


# ---------------------------------------------------------------- pairing

def test_pairing_reports_update_the_device(engine):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "Mahmoud's iPhone"), paired=False)
    send(engine, "bt_pair", {"device_id": PHONE})
    assert engine.state["bluetooth"]["pairing"]["status"] == "pairing"
    send(engine, "BLE_PAIRING", {"device_id": PHONE, "status": "confirm", "pin": "482913"}, "bluetooth")
    assert engine.state["bluetooth"]["pairing"]["pin"] == "482913"
    send(engine, "BLE_PAIRING", {"device_id": PHONE, "status": "paired"}, "bluetooth")
    assert engine.state["bluetooth"]["pairing"]["status"] == "paired" and engine.state["bluetooth"]["pairing"]["pin"] == "482913"
    assert engine.state["bluetooth"]["devices"][0]["paired"] is True


@pytest.mark.parametrize("payload", [
    {"device_id": OTHER, "status": "paired"},
    {"device_id": PHONE, "status": "done"},
    {"device_id": PHONE, "status": "confirm", "pin": "12ab"},
    {"device_id": PHONE, "status": "confirm", "pin": "123456789"},
])
def test_invalid_pairing_reports_are_rejected(engine, payload):
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "iPhone"), paired=False)
    send(engine, "bt_pair", {"device_id": PHONE})
    with pytest.raises(ValueError):
        send(engine, "BLE_PAIRING", payload, "bluetooth")
    assert engine.state["bluetooth"]["pairing"]["status"] == "pairing"


def test_pairing_needs_a_discovered_phone_and_a_running_service(engine):
    discover(engine, (PHONE, "iPhone"), paired=False)
    with pytest.raises(ValueError):
        send(engine, "bt_pair", {"device_id": PHONE})  # Bluetooth worker offline.
    engine.worker_status("bluetooth", True)
    with pytest.raises(ValueError):
        send(engine, "bt_pair", {"device_id": OTHER})
    engine.worker_status("bluetooth", False)
    assert engine.state["bluetooth"]["pairing"] is None


def test_discovery_keeps_a_phone_whose_name_and_class_have_not_arrived():
    beacon = "C0:11:22:33:44:55"
    rows = merge_devices([{"id": OTHER, "name": "", "kind": "classic", "paired": False, "rssi": -60, "category": "other", "gatt": False},
                          {"id": PHONE, "name": "", "kind": "classic", "paired": False, "rssi": -60, "category": "phone", "gatt": False}],
                         [{"id": beacon, "name": "", "kind": "ble", "paired": False, "rssi": -40, "category": "other", "gatt": False}])
    # A Classic device answers an inquiry only while discoverable, so it stays even before its class arrives;
    # anonymous BLE beacons do not. Phones sort first.
    assert [r["id"] for r in rows] == [PHONE, OTHER]


def test_an_iphone_advertising_nearby_is_recognised_but_only_when_close():
    nearby_info = {0x004C: bytes.fromhex("10063b1d443ad468")}
    assert apple_nearby(nearby_info, -50)
    assert not apple_nearby(nearby_info, -90)  # Someone else's phone across the room.
    assert not apple_nearby({0x004C: bytes.fromhex("1219904a45")}, -50)  # Find My / AirTag frames are not phones.
    assert not apple_nearby({0x0075: bytes.fromhex("10")}, -50)
    assert not apple_nearby(None, -50)


def test_a_phone_that_answered_once_stays_listed_without_a_signal():
    recent = {}
    row = {"id": PHONE, "name": "Mahmoud's iPhone", "kind": "classic", "paired": False, "rssi": -58, "category": "phone", "gatt": False}
    assert remember(recent, [row], 0.0)[0]["rssi"] == -58
    later = remember(recent, [], 30.0)
    assert [r["id"] for r in later] == [PHONE] and later[0]["rssi"] is None  # Listed, but never counts as near.
    assert remember(recent, [], 200.0) == []


def test_the_coordinator_reports_an_iphone_that_is_near_but_hidden(engine):
    send(engine, "BLE_DEVICES", {"devices": [], "apple_nearby": True}, "bluetooth")
    assert engine.state["bluetooth"]["apple_nearby"] is True
    send(engine, "BLE_DEVICES", {"devices": []}, "bluetooth")
    assert engine.state["bluetooth"]["apple_nearby"] is False


# ---------------------------------------------------------------- hand pointer zone

def test_pointer_over_the_interface_suspends_hand_grabs_and_air_drawing(engine):
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    engine.worker_status("vision", True)
    pose = {"landmarks": [], "hands": [hand()], "hand_tracking": True, "control_epoch": engine.state["session"]["gesture_epoch"]}
    send(engine, "POSE_FRAME", pose, "vision")
    send(engine, "set_mode", {"mode": "hand"})
    send(engine, "virtual_hand", {"enabled": False})
    assert engine.worker_context()["air_draw"]
    send(engine, "pointer_zone", {"zone": "ui"})
    assert not engine.worker_context()["air_draw"]
    send(engine, "POSE_FRAME", {**pose, "control_epoch": engine.state["session"]["gesture_epoch"]}, "vision")
    assert engine.state["hand_control"]["message"] == "Point at the specimen to grab it"
    send(engine, "pointer_zone", {"zone": "stage"})
    send(engine, "POSE_FRAME", {**pose, "control_epoch": engine.state["session"]["gesture_epoch"]}, "vision")
    assert engine.state["hand_control"]["message"] != "Point at the specimen to grab it"
    assert engine.worker_context()["air_draw"]
    with pytest.raises(ValueError):
        send(engine, "pointer_zone", {"zone": "everywhere"})


# ---------------------------------------------------------------- narration

def test_read_aloud_narrates_the_layer_text_shown_for_the_learner(engine):
    engine.worker_status("bluetooth", True)
    link(engine, PHONE, "Sara", "experienced")
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    send(engine, "layer", {"layer": "dentin"})
    send(engine, "read_aloud")
    content = engine.snapshot()["content"]
    assert engine.state["narration"]["text"] == f"{content['layer_title']}. {content['layer_text']}"
    send(engine, "stop_reading")
    assert engine.state["narration"] is None


def test_turning_voice_off_cancels_narration(engine):
    send(engine, "read_aloud")
    send(engine, "voice", {"enabled": False})
    assert engine.state["narration"] is None and engine.state["voice"]["enabled"] is False
    with pytest.raises(ValueError):
        send(engine, "voice", {"enabled": "yes"})


def test_spoken_text_is_cleaned_and_bounded():
    assert clean_text("  Enamel.\n\tHardest\x00 tissue  ") == "Enamel. Hardest tissue"
    assert len(clean_text("a" * 5000)) == MAX_CHARS
    assert clean_text(None) == ""


def test_read_aloud_supports_arabic_language_and_rejects_unknown_lang(engine):
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    send(engine, "layer", {"layer": "enamel"})
    send(engine, "read_aloud", {"lang": "ar"})
    assert engine.state["narration"]["lang"] == "ar"
    assert engine.state["narration"]["text_ar"]
    with pytest.raises(ValueError):
        send(engine, "read_aloud", {"lang": "fr"})


def test_speech_script_selects_voice_by_language():
    from backend.speech import script_for

    assert "en-*" in script_for("en")
    assert "ar-*" in script_for("ar")


async def test_hub_narrate_uses_arabic_text_and_sets_browser_fallback_when_voice_missing(tmp_path):
    from backend.app import Hub

    store = Store(tmp_path / "narrate.db")
    try:
        hub = Hub(Engine(store, phone_gate=False))
        calls = []

        class StubSpeaker:
            available = True
            process = None

            async def say(self, text, lang="en"):
                calls.append((text, lang))
                return False  # Simulate Windows without an ar-* SAPI voice

            async def stop(self):
                pass

        hub.speaker = StubSpeaker()
        send(hub.engine, "read_aloud", {"lang": "ar"})
        await hub.narrate()
        assert calls == [(hub.engine.state["narration"]["text_ar"], "ar")]
        assert hub.engine.state["narration"]["browser_fallback"] is True
    finally:
        store.close()


# ---------------------------------------------------------------- workers follow the server

def test_a_worker_notices_when_the_server_that_started_it_has_gone():
    import subprocess
    import sys

    from backend.workers.client import ParentWatch

    server = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        watch = ParentWatch(server.pid)
        assert watch.alive()
    finally:
        server.kill()
        server.wait()
    assert not watch.alive()
