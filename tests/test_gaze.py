"""Gaze tracking: a small {x, y} the vision worker computes from the same FaceLandmarker instance
backend/expression.py already runs for blendshapes. Synthetic coordinates, not live eye tracking.
"""
from test_phase3 import clock, engine, send  # noqa: F401 (fixtures)


def frame(engine, gaze=None, expression_scores=None):
    payload = {"landmarks": [], "hands": [], "hand_tracking": True, "control_epoch": engine.state["session"]["gesture_epoch"],
               "faces": {"count": 1, "largest": 0.2}}
    if expression_scores is not None:
        payload["expression"] = expression_scores
    if gaze is not None:
        payload["gaze"] = gaze
    return send(engine, "POSE_FRAME", payload, "vision")


def test_gaze_is_stored_under_its_own_state_key_separate_from_face_id(engine):
    assert engine.state["gaze"] is None
    frame(engine, gaze={"x": 0.3, "y": -0.2})
    assert engine.state["gaze"] == {"x": 0.3, "y": -0.2}
    # Face ID's own state is untouched by gaze frames.
    assert engine.state["face"]["available"] is False


def test_gaze_out_of_range_is_rejected(engine):
    with __import__("pytest").raises(ValueError):
        frame(engine, gaze={"x": 5.0, "y": 0.0})


def test_gaze_is_logged_to_csv_only_for_a_signed_in_learner(engine, tmp_path):
    engine.store.gaze_log_path = tmp_path / "gaze_log.csv"
    frame(engine, gaze={"x": 0.1, "y": 0.1})
    assert not engine.store.gaze_log_path.exists()  # guest: nothing logged
    send(engine, "preview_profile", {"user_id": "DV-STUDENT-01"})
    frame(engine, gaze={"x": 0.2, "y": -0.1})
    assert engine.store.gaze_log_path.exists()
    rows = engine.store.gaze_log_path.read_text(encoding="utf-8").strip().splitlines()
    assert rows[0] == "timestamp,profile_id,x,y"
    assert "DV-STUDENT-01" in rows[1]


def test_gaze_and_expression_coexist_in_the_same_frame(engine):
    import backend.expression as expression
    scores = {k: 0.05 for k in expression.FEATURES}
    scores["smile"] = 0.9
    frame(engine, gaze={"x": -0.4, "y": 0.4}, expression_scores=scores)
    assert engine.state["gaze"] == {"x": -0.4, "y": 0.4}
