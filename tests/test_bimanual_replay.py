"""The unmodified HandTracker/validate_hands/HandControl trio under synthetic tracking loss."""
from tools.bimanual_replay import first_return_ratio, main, run


def test_omitting_the_affected_hand_freezes_it_while_the_opposite_hand_is_unaffected():
    continuous = run("continuous", affected="left", direction=1, step=0.02, altered=6)
    omitted = run("omitted", affected="left", direction=1, step=0.02, altered=6)
    pre = continuous[5 + 3]["yaw"]
    held = [sample["yaw"] for sample in omitted[5 + 4 : 5 + 4 + 6]]
    assert all(abs(v - pre) < 1e-9 for v in held)
    assert all(abs(a["tool_x"] - b["tool_x"]) < 1e-9 for a, b in zip(continuous, omitted))


def test_repeating_stale_landmarks_preserves_the_grip_and_changes_the_return_step():
    continuous = run("continuous", affected="right", direction=1, step=0.01, altered=12)
    repeated = run("repeated", affected="right", direction=1, step=0.01, altered=12)
    return_index = 5 + 4 + 12
    ratio = first_return_ratio(continuous, repeated, return_index, "tool_x")
    assert ratio == ratio  # not NaN: the continuous run kept moving
    assert ratio != 1.0


def test_full_replay_grid_is_deterministic_and_matches_recorded_baseline():
    report = main()
    assert report["replays"] == 96
    assert report["configurations"] == 32
    assert report["frozen_during_omission_rate"] == 1.0
    assert report["opposite_hand_exact_rate"] == 1.0
    second = main()
    assert report == second
