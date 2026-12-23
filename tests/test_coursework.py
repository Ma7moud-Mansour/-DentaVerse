import pytest

from backend.engine import Engine
from backend.protocol import Message
from backend.storage import Store


def test_course_roles_and_release(tmp_path):
    store = Store(tmp_path / "course.db")
    engine = Engine(store, phone_gate=False)

    def send(action, **data):
        engine.apply(Message(source="ui", type=action, payload=data, session_id=engine.state["session"]["id"]))

    def switch(uid):
        send("preview_profile", user_id=uid)
        return engine.snapshot()["course"]["tasks"]

    with pytest.raises(ValueError):
        send("course_assign", tooth="fdi_36", text="Test")
    switch("DV-TEACHER-01")
    send("course_assign", tooth="fdi_36", text="Count the roots")
    switch("DV-STUDENT-01")
    send("course_answer", id=1, text="Two")
    with pytest.raises(ValueError):
        send("course_answer", id=1, text="Again")
    with pytest.raises(ValueError):
        send("course_grade", id=1, score=10, role="examiner")
    other = store.create_learner("Another", "beginner")
    assert not switch(other["id"])[0]["entries"]
    switch("DV-EXAMINER-01")
    with pytest.raises(ValueError):
        send("course_grade", id=1, score=9)
    switch("DV-STUDENT-02")
    send("course_feedback", id=1, text="Good observation")
    switch("DV-COORD-01")
    with pytest.raises(ValueError):
        send("course_publish", id=1)
    switch("DV-EXAMINER-01")
    with pytest.raises(ValueError):
        send("course_grade", id=1, score=11)
    send("course_grade", id=1, score=0)
    assert "score" not in switch("DV-STUDENT-01")[0]["entries"][0]
    switch("DV-COORD-01")
    send("course_publish", id=1)
    engine = Engine(store, phone_gate=False)
    assert switch("DV-STUDENT-01")[0]["entries"][0]["score"] == 0
    store.close()


@pytest.mark.parametrize("role", ["coordinator", "examiner"])
def test_linked_roles_preserve_learning_level(role):
    store = Store(":memory:")
    user = store.create_learner("Staff", role)
    engine = Engine(store, phone_gate=True)
    engine._switch(user["id"], "face")
    assert engine.snapshot()["course"]["role"] == role
    assert engine.snapshot()["profile"]["level"] == "experienced"
    engine.state["locked"] = {"user": "Staff"}
    assert engine.snapshot()["course"] is None
    store.close()
