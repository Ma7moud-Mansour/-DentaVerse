"""Optional, consented enrollment screenshot: saved only when asked for, deleted with the face."""
import base64
from pathlib import Path

import pytest

from backend import faceid
from backend.engine import Engine
from backend.protocol import Message
from backend.storage import Store
from test_faceid import camera_on, person, seen, view  # noqa: F401 (fixtures/helpers)
from test_phase3 import clock  # noqa: F401 (fixture)

FIXTURE_IMAGE = {"data": base64.b64encode((Path(__file__).parent / "fixtures/preview-synthetic.jpg").read_bytes()).decode(),
                 "width": 320, "height": 180}


@pytest.fixture
def engine(tmp_path):
    store = Store(tmp_path / "dentaverse.db")
    yield Engine(store)
    store.close()


def send(engine, kind, payload=None, source="ui"):
    return engine.apply(Message(source=source, type=kind, payload=dict(payload or {}), session_id=engine.state["session"]["id"]))


def enrol_with_frame(engine, clock, base, save_photo, image=FIXTURE_IMAGE, name="Mona", level="beginner", seed=0):
    camera_on(engine)
    if image is not None:
        ack = send(engine, "POSE_FRAME", {"landmarks": [], "image": image}, "vision")
        assert ack["status"] in {"preview", "context"}
    send(engine, "face_enroll", {"name": name, "level": level, "save_photo": save_photo})
    for i in range(faceid.ENROLL_SAMPLES):
        clock.t += faceid.ENROLL_SPACING + 0.01
        seen(engine, view(base, seed + i))
    return engine.state["face"]["enrolled"]["user_id"]


def test_consent_saves_a_photo_and_sign_in_never_needs_it(engine, clock):
    user_id = enrol_with_frame(engine, clock, person(1), save_photo=True)
    assert engine.state["face"]["enrolled"]["has_photo"] is True
    assert engine.store.has_enrollment_photo(user_id)
    # Face sign-in itself works purely from the embedding -- deleting the saved photo by hand
    # must not touch the face enrollment or break sign-in.
    engine.store.delete_enrollment_photo(user_id)
    assert not engine.store.has_enrollment_photo(user_id)
    assert engine.state["identity_source"] == "face"


def test_no_consent_never_saves_a_photo(engine, clock):
    user_id = enrol_with_frame(engine, clock, person(2), save_photo=False)
    assert not engine.store.has_enrollment_photo(user_id)


def test_forgetting_the_face_deletes_its_photo_too(engine, clock):
    user_id = enrol_with_frame(engine, clock, person(3), save_photo=True)
    assert engine.store.has_enrollment_photo(user_id)
    send(engine, "sign_out", {"confirm": True})
    send(engine, "face_forget", {"user_id": user_id})
    assert not engine.store.has_enrollment_photo(user_id)


def test_stale_frame_saves_nothing_even_with_consent(engine, clock):
    camera_on(engine)
    send(engine, "POSE_FRAME", {"landmarks": [], "image": FIXTURE_IMAGE}, "vision")
    engine.state["vision"]["pose"]["timestamp"] -= 5.0  # Simulate the one frame we had going stale.
    user_id = enrol_with_frame(engine, clock, person(4), save_photo=True, image=None, name="Lina")
    assert engine.state["face"]["enrolled"]["has_photo"] is False
    assert not engine.store.has_enrollment_photo(user_id)


def test_in_memory_store_silently_skips_photo_saving():
    store = Store(":memory:")
    assert store.save_enrollment_photo("DV-STUDENT-01", b"\xff\xd8\xff") is False
    assert not store.has_enrollment_photo("DV-STUDENT-01")
    store.close()
