"""EXTRA-WARNING-01 acceptance scenarios: approach, retreat, parallel pass, tool switch, jitter --
run with deterministic synthetic tip paths, never fabricated human-trial data (see AGENTS.md)."""
import pytest

from backend.warnings_engine import DANGER_ZONE, WarningTracker

CENTER = DANGER_ZONE["center"]
RADIUS = DANGER_ZONE["radius"]


def outward_point(distance):
    return (CENTER[0], CENTER[1] - RADIUS - distance, CENTER[2])


@pytest.mark.parametrize("mode", ["off", "distance", "predictive"])
def test_rejects_unknown_mode_and_accepts_the_three_official_modes(mode):
    WarningTracker(mode)  # must not raise
    with pytest.raises(ValueError):
        WarningTracker("not-a-real-mode")


def test_mode_off_counts_violations_silently_without_ever_messaging():
    tracker = WarningTracker("off")
    result = tracker.update(CENTER, now=0.0)
    assert result["violation"] is True
    assert result["message"] is None
    assert result["level"] == "violation"
    assert tracker.violation_count == 1


def test_distance_mode_warns_before_contact_on_a_straight_approach():
    tracker = WarningTracker("distance")
    levels = []
    for step, d in enumerate([0.4, 0.2, 0.1, 0.02, -0.01]):
        levels.append(tracker.update(outward_point(d), now=step * 0.1)["level"])
    assert levels[0] == "safe"
    assert "caution" in levels
    assert levels[-1] == "violation"
    assert levels.index("caution") < levels.index("violation")


def test_retreating_away_from_the_boundary_never_reaches_violation():
    tracker = WarningTracker("distance")
    results = [tracker.update(outward_point(d), now=i * 0.1) for i, d in enumerate([0.01, 0.05, 0.2, 0.5])]
    assert not any(r["violation"] for r in results)
    assert not tracker.violated


def test_a_parallel_pass_that_never_enters_the_caution_band_stays_safe():
    tracker = WarningTracker("distance")
    far_path = [(CENTER[0] + 0.5, CENTER[1] + x * 0.01, CENTER[2]) for x in range(10)]
    results = [tracker.update(p, now=i * 0.05) for i, p in enumerate(far_path)]
    assert all(r["level"] == "safe" for r in results)


def test_predictive_mode_warns_no_later_than_distance_mode_on_the_same_fast_approach():
    approach = [outward_point(d) for d in [0.6, 0.45, 0.3, 0.15]]
    distance_tracker, predictive_tracker = WarningTracker("distance"), WarningTracker("predictive")
    distance_first_warning = next((i for i, p in enumerate(approach)
        if distance_tracker.update(p, now=i * 0.05)["level"] != "safe"), None)
    predictive_first_warning = next((i for i, p in enumerate(approach)
        if predictive_tracker.update(p, now=i * 0.05)["level"] != "safe"), None)
    assert predictive_first_warning is not None
    assert distance_first_warning is None or predictive_first_warning <= distance_first_warning


def test_switching_tool_mid_attempt_resets_velocity_history_without_a_stale_prediction():
    tracker = WarningTracker("predictive")
    tracker.update(outward_point(0.4), now=0.0)
    tracker.update(outward_point(0.3), now=0.05)  # fast approach -- builds velocity history
    tracker.history.clear()  # the caller does this on tool_switch, per tools/warning_study.py
    result = tracker.update(outward_point(0.3), now=5.0)  # same distance, long real gap after switch
    assert result["predicted_distance"] is None  # no stale velocity carried across the switch


def test_jitter_right_at_the_boundary_does_not_flap_level_classification_unpredictably():
    tracker = WarningTracker("distance")
    jitter = [outward_point(d) for d in [0.01, -0.005, 0.015, -0.002, 0.012]]
    levels = {tracker.update(p, now=i * 0.02)["level"] for i, p in enumerate(jitter)}
    assert levels <= {"caution", "violation"}  # never reports "safe" once already this close
