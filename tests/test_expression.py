"""Phase IV: facial expression monitoring and the adaptive interface.

Scores here are synthetic blendshape values; they test the rules and the adaptation, not live accuracy.
"""
from types import SimpleNamespace

import pytest

from backend import expression
from backend.context import content_for
from backend.expression import ExpressionTracker, classify
from test_phase3 import clock, engine, send  # noqa: F401 (fixtures)

NEUTRAL = {k: 0.05 for k in expression.FEATURES}


def face(**scores):
    return {**NEUTRAL, **scores}


def frame(engine, scores, count=1):
    payload = {"landmarks": [], "hands": [], "hand_tracking": True, "control_epoch": engine.state["session"]["gesture_epoch"],
               "faces": {"count": count, "largest": 0.2}, "expression": scores}
    return send(engine, "POSE_FRAME", payload, "vision")


def hold(engine, clock, scores, seconds, count=1, step=0.2):
    for _ in range(int(seconds / step) + 1):
        clock.t += step
        frame(engine, scores, count)


def test_rules():
    assert classify(face()) == "neutral"
    assert classify(face(smile=0.7)) == "happy"
    assert classify(face(brow_up=0.6, eyes_wide=0.4)) == "surprised"
    assert classify(face(brow_down=0.5)) == "confused"
    assert classify(face(frown=0.4, brow_up=0.35)) == "sad"
    assert classify(face(brow_down=0.5, smile=0.5)) == "happy"


def test_summarise_averages_left_and_right():
    cats = [SimpleNamespace(category_name=n, score=s) for n, s in
            [("mouthSmileLeft", 0.8), ("mouthSmileRight", 0.6), ("browInnerUp", 0.3), ("eyeBlinkLeft", 1.0)]]
    out = expression.summarise(cats)
    assert out["smile"] == 0.7 and out["brow_up"] == 0.3 and out["eyes_closed"] == 0.5 and set(out) == set(expression.FEATURES)


def test_validation():
    with pytest.raises(ValueError):
        expression.validate({"smile": 0.5})
    with pytest.raises(ValueError):
        expression.validate(face(smile=1.5))
    assert expression.validate(face())["smile"] == 0.05


def test_emotion_must_hold_before_it_is_published():
    t = ExpressionTracker()
    assert t.update(face(brow_down=0.6), 0.0) is None
    for i in range(1, 12):
        t.update(face(brow_down=0.6), i * 0.2)
    assert t.current is None  # 2.2 s < hold for confused
    t.update(face(brow_down=0.6), 2.8)
    assert t.current["label"] == "confused"


def test_a_blink_is_not_tired_but_closed_eyes_are():
    t = ExpressionTracker()
    t.update(face(eyes_closed=0.9), 0.0)
    t.update(face(), 0.2)
    for i in range(2, 20):
        t.update(face(), i * 0.2)
    assert t.current["label"] == "neutral"
    for i in range(20, 36):
        t.update(face(eyes_closed=0.9), i * 0.2)
    assert t.current["label"] == "tired"


def test_confused_learner_gets_simpler_text_and_a_hint(engine, clock):
    engine.state["profile"]["level"] = "experienced"
    before = content_for(engine.state)
    hold(engine, clock, face(brow_down=0.6), 3.5)
    assert engine.state["context"]["emotion"] == {"label": "confused", "dismissed": False}
    content = content_for(engine.state)
    assert content["adapt"]["mood"] == "confused" and content["adapt"]["simplify"]
    assert len(content["layer_text"]) < len(before["layer_text"])  # depth paragraph removed
    assert content["hint"].startswith("Tip:")
    assert any(b["kind"] == "emotion" and b["mood"] == "confused" for b in content["adapt"]["banners"])


def test_surprised_beginner_sees_extra_detail(engine, clock):
    plain = content_for(engine.state)["layer_text"]
    hold(engine, clock, face(brow_up=0.7, eyes_wide=0.5), 1.5)
    content = content_for(engine.state)
    assert content["adapt"]["more_detail"] and len(content["layer_text"]) > len(plain)


def test_dismissing_hides_the_suggestion_but_keeps_sensing(engine, clock):
    hold(engine, clock, face(smile=0.8), 1.5)
    assert content_for(engine.state)["adapt"]["mood"] == "happy"
    send(engine, "dismiss_emotion")
    assert content_for(engine.state)["adapt"]["mood"] is None
    hold(engine, clock, face(smile=0.8), 1.0)
    assert engine.state["context"]["emotion"]["dismissed"] is True
    with pytest.raises(ValueError):
        engine.state["context"]["emotion"] = None
        send(engine, "dismiss_emotion")


def test_tired_learner_can_take_a_break(engine, clock):
    hold(engine, clock, face(eyes_closed=0.9), 3.0)
    assert engine.state["context"]["emotion"]["label"] == "tired"
    send(engine, "dismiss_emotion", {"rest": True})
    assert engine.state["session"]["paused"]


def test_two_faces_never_drive_the_mood(engine, clock):
    hold(engine, clock, face(smile=0.9), 3.0, count=2)
    assert engine.state["context"]["emotion"] is None


def test_camera_loss_clears_the_mood(engine, clock):
    engine.worker_status("vision", True)
    hold(engine, clock, face(smile=0.8), 1.5)
    engine.worker_status("vision", False)
    assert engine.state["context"]["emotion"] is None


def test_worker_without_expression_model_changes_nothing(engine, clock):
    payload = {"landmarks": [], "hands": [], "hand_tracking": True, "control_epoch": 0, "faces": {"count": 1, "largest": 0.2}}
    send(engine, "POSE_FRAME", payload, "vision")
    assert engine.state["context"]["emotion"] is None
