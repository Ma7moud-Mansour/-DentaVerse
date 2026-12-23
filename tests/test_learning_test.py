"""Server-graded pre/post learning test: grading, the engine action, and the stored gain."""
import pytest

from backend import learning_test
from backend.protocol import Message
from backend.storage import Store
from test_phase3 import engine  # noqa: F401 (fixture)


def send(engine, kind, payload=None):
    return engine.apply(Message(source="ui", type=kind, payload=dict(payload or {}), session_id=engine.state["session"]["id"]))


def test_grading_counts_only_matching_choices():
    all_right = {q["id"]: q["correct"] for q in learning_test.QUESTIONS}
    assert learning_test.grade(all_right) == {"score": len(learning_test.QUESTIONS), "total": len(learning_test.QUESTIONS)}
    assert learning_test.grade({})["score"] == 0
    # An unanswered or garbage question counts wrong, never raises.
    partial = {"q1": learning_test.QUESTIONS[0]["correct"], "q2": 99, "nonexistent": 0}
    assert learning_test.grade(partial)["score"] == 1


def test_public_questions_never_reveal_the_correct_choice():
    for q in learning_test.public_questions():
        assert set(q) == {"id", "prompt", "choices"}


def test_grading_rejects_a_non_mapping():
    with pytest.raises(ValueError):
        learning_test.grade(["not", "a", "dict"])


def test_engine_grades_server_side_and_a_client_cannot_inflate_its_own_score(engine):
    send(engine, "preview_profile", {"user_id": "DV-STUDENT-01"})
    wrong = {q["id"]: (q["correct"] + 1) % len(q["choices"]) for q in learning_test.QUESTIONS}
    send(engine, "learning_test_submit", {"phase": "pre", "answers": wrong})
    assert engine.state["learning_test"]["pre"]["score"] == 0  # every answer wrong, regardless of a submitted "score"

    all_right = {q["id"]: q["correct"] for q in learning_test.QUESTIONS}
    send(engine, "learning_test_submit", {"phase": "post", "answers": all_right})
    assert engine.state["learning_test"]["post"]["score"] == len(learning_test.QUESTIONS)

    gain = engine.store.learning_test_gain("DV-STUDENT-01")
    assert gain["pre"] == 0 and gain["post"] == len(learning_test.QUESTIONS) and gain["gain"] == len(learning_test.QUESTIONS)


def test_learning_test_requires_an_identified_learner_and_a_valid_phase(engine):
    with pytest.raises(ValueError):
        send(engine, "learning_test_submit", {"phase": "pre", "answers": {}})  # still guest
    send(engine, "preview_profile", {"user_id": "DV-STUDENT-01"})
    with pytest.raises(ValueError):
        send(engine, "learning_test_submit", {"phase": "midterm", "answers": {}})


def test_gain_is_none_until_both_phases_exist():
    store = Store(":memory:")
    assert store.learning_test_gain("DV-STUDENT-01") is None
    store.save_learning_test("DV-STUDENT-01", "pre", 2, 6)
    assert store.learning_test_gain("DV-STUDENT-01") is None
    store.save_learning_test("DV-STUDENT-01", "post", 5, 6)
    assert store.learning_test_gain("DV-STUDENT-01") == {"pre": 2, "post": 5, "total": 6, "gain": 3}
    store.close()
