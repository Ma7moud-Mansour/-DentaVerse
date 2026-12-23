"""Phase IV: capture the learner's UserID with face identification.

Embeddings here are synthetic 128-number vectors (a person = a base direction plus small noise).
They exercise enrolment, matching and sign-in rules; they are not evidence of live recognition accuracy.
"""
import random
import sqlite3

import pytest

from backend import faceid
from backend.storage import Store
from test_phase3 import PHONE, clock, discover, engine, send  # noqa: F401 (fixtures)


def person(seed: int) -> list[float]:
    rng = random.Random(seed)
    return faceid.normalise([rng.gauss(0, 1) for _ in range(faceid.DIMENSIONS)])


def view(base: list[float], seed: int, noise: float = 0.25) -> list[float]:
    rng = random.Random(seed)
    return faceid.normalise([v + rng.gauss(0, noise / 11.3) for v in base])


def camera_on(engine):
    engine.worker_status("vision", True)
    send(engine, "VISION_STATUS", {"face_id": True}, "vision")


def seen(engine, embedding=None, count=None):
    payload = {"count": (1 if embedding is not None else 0) if count is None else count, "embedding": embedding}
    return send(engine, "FACE_SEEN", payload, "vision")


def enrol(engine, clock, base, name="Mona", level="beginner", user_id=None, seed=0):
    send(engine, "face_enroll", {"user_id": user_id} if user_id else {"name": name, "level": level})
    for i in range(faceid.ENROLL_SAMPLES):
        clock.t += faceid.ENROLL_SPACING + 0.01
        seen(engine, view(base, seed + i))


def test_matching_accepts_same_person_and_rejects_strangers():
    mona, omar = person(1), person(2)
    gallery = {"DV-A": faceid.mean_embedding([view(mona, i) for i in range(5)]), "DV-B": omar}
    assert faceid.best_match(view(mona, 99), gallery)[0] == "DV-A"
    assert faceid.best_match(view(omar, 98), gallery)[0] == "DV-B"
    assert faceid.best_match(person(3), gallery)[0] is None
    assert faceid.best_match(mona, {})[0] is None


def test_embedding_validation():
    with pytest.raises(ValueError):
        faceid.validate_embedding([0.1] * 10)
    with pytest.raises(ValueError):
        faceid.validate_embedding([float("nan")] + [0.1] * 127)
    with pytest.raises(ValueError):
        faceid.validate_embedding([0.0] * 128)
    assert abs(sum(v * v for v in faceid.validate_embedding([2.0] * 128)) - 1) < 1e-9


def test_new_learner_enrols_face_and_signs_in(engine, clock):
    camera_on(engine)
    mona = person(1)
    enrol(engine, clock, mona)
    users = engine.store.users()
    assert len(users) == 1 and users[0]["face"] and users[0]["device"] is None
    assert users[0]["id"].startswith("DV-F")
    assert engine.state["identity_source"] == "face"
    assert engine.state["profile"]["name"] == "Mona"
    assert engine.state["welcome"]["source"] == "face"
    assert engine.state["face"]["enroll"] is None
    # Face-only learners are never sent to the Bluetooth worker as phones to watch.
    assert engine._linked() == {}


def test_enrolled_face_signs_in_after_confirmations(engine, clock):
    camera_on(engine)
    mona = person(1)
    enrol(engine, clock, mona)
    user_id = engine.state["profile"]["id"]
    send(engine, "sign_out", {"confirm": True})
    assert engine.state["identity_source"] == "signed_out"
    # Still in view after signing out: must leave the camera before signing in again.
    for i in range(5):
        seen(engine, view(mona, 50 + i))
    assert engine.state["identity_source"] == "signed_out"
    seen(engine)
    clock.t += faceid.LEAVE_AFTER + 0.1
    seen(engine)
    for i in range(faceid.CONFIRMATIONS - 1):
        seen(engine, view(mona, 60 + i))
        assert engine.state["identity_source"] == "signed_out"
    seen(engine, view(mona, 70))
    assert engine.state["identity_source"] == "face" and engine.state["profile"]["id"] == user_id


def test_stranger_and_crowds_do_not_sign_in(engine, clock):
    camera_on(engine)
    enrol(engine, clock, person(1))
    send(engine, "sign_out", {"confirm": True})
    seen(engine)
    clock.t += faceid.LEAVE_AFTER + 0.1
    seen(engine)
    for i in range(6):
        seen(engine, view(person(9), i))
    assert engine.state["identity_source"] == "signed_out"
    assert engine.state["face"]["match"]["user_id"] is None
    for _ in range(6):
        seen(engine, count=2)
    assert engine.state["identity_source"] == "signed_out"
    with pytest.raises(ValueError):
        seen(engine, view(person(1), 1), count=2)


def test_phone_sign_in_is_not_taken_over_by_another_face(engine, clock):
    camera_on(engine)
    enrol(engine, clock, person(1), name="Mona")
    send(engine, "sign_out", {"confirm": True})
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "Omar's iPhone"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "Omar", "level": "experienced"})
    assert engine.state["identity_source"] == "bluetooth"
    seen(engine)
    clock.t += faceid.LEAVE_AFTER + 0.1
    for i in range(6):
        seen(engine, view(person(1), i))
    assert engine.state["profile"]["name"] == "Omar" and engine.state["identity_source"] == "bluetooth"


def test_existing_learner_enrols_face_and_refuses_duplicate_face(engine, clock):
    camera_on(engine)
    engine.worker_status("bluetooth", True)
    discover(engine, (PHONE, "Omar's iPhone"))
    send(engine, "bt_link", {"device_id": PHONE, "name": "Omar", "level": "experienced"})
    omar = engine.state["profile"]["id"]
    enrol(engine, clock, person(2), user_id=omar)
    assert next(u for u in engine.store.users() if u["id"] == omar)["face"]
    assert engine.state["identity_source"] == "bluetooth"
    # The same face cannot be enrolled again as a different learner.
    enrol(engine, clock, person(2), name="Impostor", seed=20)
    assert engine.state["face"]["enroll"]["blocked"] is True
    assert "already enrolled as Omar" in engine.state["face"]["enroll"]["message"]
    assert len(engine.store.users()) == 1
    # Subsequent camera frames must NOT overwrite the blocked message or restart an infinite loop.
    for i in range(3):
        clock.t += faceid.ENROLL_SPACING + 0.01
        seen(engine, view(person(2), 40 + i))
    assert engine.state["face"]["enroll"]["blocked"] is True
    assert engine.state["face"]["enroll"]["samples"] == 0
    assert "already enrolled as Omar" in engine.state["face"]["enroll"]["message"]
    send(engine, "face_cancel")
    assert engine.state["face"]["enroll"] is None


def test_enrolment_restarts_when_another_face_appears(engine, clock):
    camera_on(engine)
    send(engine, "face_enroll", {"name": "Mona", "level": "beginner"})
    for i in range(3):
        clock.t += faceid.ENROLL_SPACING + 0.01
        seen(engine, view(person(1), i))
    clock.t += faceid.ENROLL_SPACING + 0.01
    seen(engine, view(person(5), 0))
    assert engine.state["face"]["enroll"]["samples"] == 1
    assert "different face" in engine.state["face"]["enroll"]["message"]


def test_forget_face_and_unlink(engine, clock):
    camera_on(engine)
    enrol(engine, clock, person(1))
    user_id = engine.state["profile"]["id"]
    send(engine, "face_forget", {"user_id": user_id})
    assert engine.store.faces() == {}
    with pytest.raises(ValueError):
        send(engine, "face_forget", {"user_id": user_id})


def test_enrolment_needs_camera_with_face_models(engine):
    with pytest.raises(ValueError):
        send(engine, "face_enroll", {"name": "Mona", "level": "beginner"})
    engine.worker_status("vision", True)
    with pytest.raises(ValueError):
        send(engine, "face_enroll", {"name": "Mona", "level": "beginner"})


def test_unchanged_face_observations_are_quiet(engine, clock):
    camera_on(engine)
    assert seen(engine, view(person(9), 0))["status"] == "applied"  # a face appeared
    assert seen(engine)["status"] == "applied"  # it left
    assert seen(engine)["status"] == "observed"  # nothing changed: no broadcast


def test_phase_iii_database_migrates_to_phone_less_learners(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, level TEXT NOT NULL,
        device TEXT NOT NULL UNIQUE, device_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("INSERT INTO users(id,name,level,device) VALUES('DV-ABC123','Omar','beginner',?)", (PHONE,))
    db.commit()
    db.close()
    store = Store(path)
    assert store.users()[0]["device"] == PHONE
    learner = store.create_learner("Mona", "experienced")
    store.save_face(learner["id"], person(1), 5)
    assert {u["name"] for u in store.users()} == {"Omar", "Mona"}
    store.unlink(learner["id"])
    assert store.faces() == {}
    store.close()


def test_worker_embedder_runs_on_a_blank_frame():
    """Model/API initialisation only: a blank frame has no face. Not evidence of live recognition."""
    root = faceid.Path(__file__).resolve().parents[1] / "models"
    detector, recognizer = root / "face_detection_yunet_2023mar.onnx", root / "face_recognition_sface_2021dec.onnx"
    if not detector.is_file() or not recognizer.is_file():
        pytest.skip("Face identification models not downloaded")
    np = pytest.importorskip("numpy")
    embedder = faceid.FaceEmbedder(detector, recognizer)
    assert embedder.embed(np.zeros((480, 640, 3), np.uint8)) == {"count": 0, "embedding": None}


def test_another_face_never_switches_a_signed_in_learner(engine, clock):
    """Borham stays signed in while Eyad looks at the camera; Eyad signs in only after Borham signs out."""
    camera_on(engine)
    borham, eyad = person(1), person(2)
    enrol(engine, clock, borham, name="Borham")
    borham_id = engine.state["profile"]["id"]
    enrol(engine, clock, eyad, name="Eyad", seed=30)  # enrolled while Borham is signed in
    assert engine.state["profile"]["id"] == borham_id
    eyad_id = next(u["id"] for u in engine.store.users() if u["name"] == "Eyad")
    for i in range(6):
        seen(engine, view(eyad, 40 + i))
    assert engine.state["profile"]["id"] == borham_id and engine.state["identity_source"] == "face"
    assert engine.state["face"]["match"]["user_id"] == eyad_id
    send(engine, "sign_out", {"confirm": True})
    for i in range(faceid.CONFIRMATIONS):
        seen(engine, view(eyad, 50 + i))
    assert engine.state["profile"]["id"] == eyad_id and engine.state["welcome"]["name"] == "Eyad"
    # And back: Eyad signs out, steps away; Borham looks at the camera and gets his own workspace.
    send(engine, "sign_out", {"confirm": True})
    seen(engine)
    clock.t += faceid.LEAVE_AFTER + 0.1
    for i in range(faceid.CONFIRMATIONS):
        seen(engine, view(borham, 60 + i))
    assert engine.state["profile"]["id"] == borham_id and engine.state["welcome"]["name"] == "Borham"
