"""The virtual hand holds the tooth and turns it one to one. Synthetic rigid hands only."""
import copy
import math

import pytest

from backend import rotation
from backend.engine import Engine
from backend.hand_control import HandControl
from backend.hands import HandTracker, validate_hands
from backend.storage import Store
from tests.test_hand_control import advance, frame, hand, send
from tests.test_hand_turning import ASPECT, STEP, about, apart, model, see, turn

HOME = .38


@pytest.fixture
def engine():
    store = Store(":memory:")
    engine = Engine(store)
    send(engine, "select_tooth", {"tooth": 16}); send(engine, "isolate")
    engine.worker_status("vision", True); frame(engine, [])
    send(engine, "set_mode", {"mode": "hand"})
    yield engine
    store.close()


def left(pose="open", x=HOME, y=.55, turn=rotation.IDENTITY, **more):
    return {**hand("left", pose, x, y), "orientation": list(turn), **more}


def drawn(engine):
    return rotation.from_specimen(**engine.state["session"]["rotation"])


def test_new_and_older_workspaces_use_the_virtual_hand_and_the_choice_is_kept(engine):
    assert engine.state["session"]["virtual_hand"] is True
    send(engine, "virtual_hand", {"enabled": False})
    assert Engine(engine.store).state["session"]["virtual_hand"] is False
    legacy = copy.deepcopy(engine.state["session"]); legacy.pop("virtual_hand")
    engine.store.save_workspace("guest", legacy, "right")
    assert Engine(engine.store).state["session"]["virtual_hand"] is True
    with pytest.raises(ValueError):
        send(engine, "virtual_hand", {"enabled": 1})


@pytest.mark.parametrize("tool", ["hand", "explorer"])
@pytest.mark.parametrize("axis", [(1,0,0), (0,1,0), (0,0,1), (.6,.64,.48)])
def test_held_tooth_turns_exactly_with_the_palm(engine, tool, axis):
    send(engine, "tool", {"tool": tool})
    start = drawn(engine)
    frame(engine, [left()]); frame(engine, [left("fist")])
    assert apart(drawn(engine), start) < .01  # Holding does not move it.
    for degrees in range(0, 176, 25):
        frame(engine, [left("fist", turn=about(axis, degrees))])
        assert apart(drawn(engine), rotation.multiply(about(axis, degrees), start)) < .1
    assert engine.state["hand_control"]["grip"]["held"]


def test_regrabbing_continues_past_what_one_wrist_can_do(engine):
    start = drawn(engine)
    for turn in range(3):
        frame(engine, [left()]); frame(engine, [left("fist")])
        frame(engine, [left("fist", turn=about((0,1,0), 80))])
        frame(engine, [left(turn=about((0,1,0), 80))])
    assert apart(drawn(engine), rotation.multiply(about((0,1,0), 240), start)) < .1


def test_moving_a_held_tooth_does_not_turn_it(engine):
    frame(engine, [left()]); frame(engine, [left("fist")])
    before = drawn(engine)
    frame(engine, [left("fist", x=.5, y=.4)])
    assert apart(drawn(engine), before) < .01
    grip = engine.state["hand_control"]["grip"]
    assert grip["x"] > .5 and grip["y"] > .5


def test_hand_must_close_near_the_tooth(engine):
    before = drawn(engine)
    frame(engine, [left(x=.9)])
    assert not engine.state["hand_control"]["grip"]["near"]
    frame(engine, [left("fist", x=.9)]); frame(engine, [left("fist", x=.9, turn=about((0,1,0), 60))])
    assert drawn(engine) == before
    # Brought to the tooth while still closed, it takes hold there without reopening or a jump.
    frame(engine, [left("fist", turn=about((0,1,0), 60))])
    assert engine.state["hand_control"]["grip"]["held"] and drawn(engine) == before
    frame(engine, [left("fist", turn=about((0,1,0), 90))])
    assert apart(drawn(engine), before) == pytest.approx(30, abs=.1)


def test_curled_hand_that_reads_as_a_pinch_keeps_the_tooth_while_the_other_pinches_a_tool(engine):
    send(engine, "tool", {"tool": "explorer"})
    frame(engine, [left(), hand("right")]); frame(engine, [left("fist"), hand("right", "pinch")])
    curled = left("fist", turn=about((0,0,1), 30), gesture="pinch", pinch_ratio=.1)
    frame(engine, [curled, hand("right", "pinch")])
    assert engine.state["hand_control"]["phase"] == "bimanual"
    assert engine.state["session"]["zoom"] == 1
    assert engine.state["session"]["rotation"]["roll"] != 0


def test_both_open_finger_pinches_still_zoom(engine):
    frame(engine, [left(x=.3), hand("right")])
    frame(engine, [left("pinch", x=.3), hand("right", "pinch")])
    frame(engine, [left("pinch", x=.2), hand("right", "pinch", x=.8)])
    assert engine.state["session"]["zoom"] > 1.3
    assert engine.state["session"]["rotation"] == {"yaw": 0, "pitch": 0, "roll": 0}


def test_blink_keeps_the_hold_and_a_real_loss_releases_it(engine):
    frame(engine, [left()]); frame(engine, [left("fist")])
    before = drawn(engine)
    frame(engine, []); advance(engine, .07)
    frame(engine, [left("fist", turn=about((0,1,0), 40))])
    assert apart(drawn(engine), before) < .01  # Continues from where the hand came back.
    frame(engine, [left("fist", turn=about((0,1,0), 60))])
    assert apart(drawn(engine), before) == pytest.approx(20, abs=.1)
    # Closed again within two seconds: goes on, still without a jump.
    frame(engine, []); advance(engine, 1)
    frame(engine, [left("fist")]); frame(engine, [left("fist", turn=about((0,1,0), 10))])
    assert apart(drawn(engine), before) == pytest.approx(30, abs=.1)
    frame(engine, []); advance(engine, 3)
    held = drawn(engine)
    frame(engine, [left("fist")]); frame(engine, [left("fist", turn=about((1,0,0), 60))])
    assert drawn(engine) == held


def test_right_hand_does_not_turn_the_tooth_and_may_use_the_interface_meanwhile(engine):
    frame(engine, [hand("right")]); frame(engine, [hand("right", "fist")]); frame(engine, [hand("right", "fist", x=.9)])
    assert engine.state["session"]["rotation"]["yaw"] == 0
    assert "left hand" in engine.state["hand_control"]["message"]
    send(engine, "pointer_zone", {"zone": "ui"})
    frame(engine, [left(), hand("right")]); frame(engine, [left("fist"), hand("right", "pinch")])
    frame(engine, [left("fist", turn=about((0,1,0), 40)), hand("right", "pinch")])
    assert abs(engine.state["session"]["rotation"]["yaw"]) > 20


def test_swapped_hands_hold_with_the_right(engine):
    send(engine, "hand_swap", {"enabled": True})
    right = lambda pose, turn=rotation.IDENTITY: {**hand("right", pose, .62, .55), "orientation": list(turn)}
    frame(engine, [right("open")]); frame(engine, [right("fist")]); frame(engine, [right("fist", about((0,1,0), 40))])
    assert abs(engine.state["session"]["rotation"]["yaw"]) > 30
    assert engine.state["hand_control"]["grip"]["side"] == "right"


def test_specimen_angles_round_trip_and_stay_storable():
    for axis in [(1,0,0), (0,1,0), (0,0,1), (.6,.64,.48)]:
        for degrees in range(-180, 181, 15):
            q = about(axis, degrees); angles = rotation.to_specimen(q)
            assert abs(angles["pitch"]) <= 100 and abs(angles["yaw"]) <= 180 and abs(angles["roll"]) <= 180
            assert apart(rotation.from_specimen(**angles), q) < .1
    assert rotation.to_specimen(rotation.from_specimen(30, 10, -20)) == pytest.approx({"yaw": 30, "pitch": 10, "roll": -20})


@pytest.mark.parametrize("turn", [rotation.IDENTITY, about((0,1,0), 70), about((1,.3,0), 150)])
@pytest.mark.parametrize("world", [True, False])
def test_drawn_fingers_match_the_camera_from_any_angle(turn, world):
    flat = HandTracker().update([see("open")], 0, ASPECT)[0]["shape"]
    tracked = validate_hands(HandTracker().update([see("open", turn, world=world)], 0, ASPECT))[0]["shape"]
    joints = [tracked[i:i+3] for i in range(0, 63, 3)]
    # An image-only source has no true depth, so tilted fingers are less exact.
    assert max(math.dist(a, flat[i*3:i*3+3]) for i, a in enumerate(joints)) < (.002 if world else .06)


@pytest.mark.parametrize("shape", [[0]*62, "hand", [0]*62+[2], [0]*62+[float("nan")]])
def test_invalid_shape_is_rejected(shape):
    value = HandTracker().update([see("open")], 0, ASPECT)[0]
    with pytest.raises(ValueError):
        validate_hands([{**value, "shape": shape}])


def test_hold_survives_the_picture_edge_without_turning_and_continues_inside(engine):
    frame(engine, [left()]); frame(engine, [left("fist")])
    before = drawn(engine)
    cut = left("fist", x=.05, turn=about((0,1,0), 90), in_frame=False, gesture="partial")
    for _ in range(12):
        advance(engine, .1); frame(engine, [cut])
        assert engine.state["hand_control"]["grip"]["held"]
    assert drawn(engine) == before
    frame(engine, [left("fist")]); frame(engine, [left("fist", turn=about((0,1,0), 30))])
    assert apart(drawn(engine), before) == pytest.approx(30, abs=.1)
    frame(engine, [left(x=-.1, in_frame=False, gesture="partial")]); advance(engine, 1); frame(engine, [])
    assert engine.state["hand_control"]["phase"] == "waiting"


def test_stray_open_fingers_freeze_the_hold_until_the_open_reading_settles(engine):
    frame(engine, [left()]); frame(engine, [left("fist")])
    before = drawn(engine)
    stray = left("open", turn=about((0,1,0), 40), gesture="fist")
    frame(engine, [stray])
    assert engine.state["hand_control"]["grip"]["held"] and drawn(engine) == before
    frame(engine, [left(turn=about((0,1,0), 40))])
    assert not engine.state["hand_control"]["grip"]["held"] and drawn(engine) == before


def named(kind, side, dx=0.0, score=.95):
    value = {**see(kind), "handedness": side, "score": score}
    value["landmarks"] = [{**p, "x": p["x"]+dx} for p in value["landmarks"]]
    return value


def names(tracker, now, *detections):
    return {round(h["center"]["x"], 1): h["id"] for h in tracker.update(list(detections), now, ASPECT)}


def test_a_hand_entering_under_the_wrong_name_is_corrected_quickly():
    tracker = HandTracker()
    for i in range(3): names(tracker, i*STEP, named("open", "left"))
    found = [names(tracker, i*STEP, named("open", "right")) for i in range(3, 20)]
    assert found[0] == {.5: "left"} and found[-1] == {.5: "right"}


def test_two_swapped_hands_are_both_corrected_but_equal_names_do_not_flicker():
    tracker = HandTracker()
    for i in range(3): names(tracker, i*STEP, named("open", "right", -.25), named("open", "left", .25))
    for i in range(3, 25): last = names(tracker, i*STEP, named("open", "left", -.25), named("open", "right", .25))
    assert sorted(last.values(), key=str) == ["left", "right"] and last[min(last)] == "left"
    for i in range(25, 90): assert names(tracker, i*STEP, named("open", "left", -.25), named("open", "left", .25)) == last


def test_a_settled_or_closed_hand_keeps_its_name_through_misreads():
    tracker = HandTracker()
    for i in range(60): names(tracker, i*STEP, named("open", "left"))
    for i in range(60, 80): assert names(tracker, i*STEP, named("open", "right")) == {.5: "left"}
    for i in range(80, 90): names(tracker, i*STEP, named("open", "left"))
    for i in range(90, 200): assert names(tracker, i*STEP, named("fist", "right")) == {.5: "left"}


def cupped(q=rotation.IDENTITY, bend=80, dx=-.2, pinch=False):
    """A hand bent only at the knuckles, the way people hold an object; each finger stays straight."""
    points = model("open")
    for k in (5, 9, 13, 17):
        for i in (k+1, k+2, k+3):
            offset = [a-b for a, b in zip(points[i], points[k])]
            points[i] = tuple(a+b for a, b in zip(points[k], turn(about((1,0,0), -bend), offset)))
    if pinch:
        points[4] = tuple(a+.004 for a in points[8])
    value = see("open")
    points = [turn(q, v) for v in points]
    value["world"] = [(x,-y,z) for x, y, z in points]
    value["landmarks"] = [{"x": .5+dx+2*x/ASPECT, "y": .5-2*y, "z": 2*z/ASPECT} for x, y, z in points]
    return {**value, "handedness": "left"}


class Live:
    """Detections through the real tracker, validation and hand control."""
    def __init__(self, tool="mirror"):
        self.now, self.tracker = 0.0, HandTracker()
        self.control = HandControl(clock=lambda: self.now)
        self.session = {"tool": tool, "virtual_hand": True, "rotation": {"yaw":0,"pitch":0,"roll":0}, "zoom": 1,
            "tool_position": {"x":0,"y":0,"z":0}, "tool_rotation": {"yaw":0,"pitch":0,"roll":0}}

    def show(self, *detections, frames=8):
        held = []
        for _ in range(frames):
            self.now += STEP
            hands = validate_hands(self.tracker.update(list(detections), self.now, ASPECT))
            actions, self.feedback = self.control.step(self.session, hands, "right", "same", ASPECT)
            for kind, payload in actions:
                assert kind != "zoom"
                if kind == "rotate":
                    self.session["rotation"] = payload
            held.append(self.feedback.get("grip", {}).get("held", False))
        return held


def test_a_natural_hold_bent_only_at_the_knuckles_takes_and_turns_the_tooth():
    live = Live()
    assert not any(live.show(cupped(bend=0)))
    seen = live.tracker.update([cupped()], live.now + STEP, ASPECT)[0]
    assert seen["extended_fingers"] >= 4  # Finger by finger this still looks like an open hand.
    assert live.show(cupped())[-1]
    assert all(live.show(cupped(about((0,1,0), 40)), frames=30))
    assert apart(rotation.from_specimen(**live.session["rotation"]), rotation.from_specimen(0, 0, 0)) == pytest.approx(40, abs=2)
    assert all(live.show(cupped(about((0,1,0), 40), bend=45)))  # Loosening a little keeps it.
    assert not live.show(cupped(about((0,1,0), 40), bend=0), frames=12)[-1]


def test_one_stray_open_frame_does_not_drop_a_natural_hold():
    live = Live()
    live.show(cupped(bend=0)); live.show(cupped())
    assert all(live.show(cupped(bend=0), frames=1) + live.show(cupped()))


def test_natural_hold_with_touching_thumb_does_not_zoom_while_the_other_hand_pinches():
    live = Live()
    right = lambda kind: named(kind, "right", .25)
    live.show(cupped(bend=0), right("open"), frames=12)
    assert live.show(cupped(pinch=True), right("pinch"), frames=12)[-1]
    assert live.feedback["phase"] == "bimanual"


def test_hold_returns_from_the_edge_even_while_the_gesture_keeps_changing():
    live = Live()
    live.show(cupped(bend=0)); live.show(cupped())
    assert all(live.show(cupped(dx=-.4), frames=20))
    for _ in range(12):  # Each reading lasts too briefly to settle.
        assert all(live.show(cupped(bend=80), frames=2) + live.show(named("fist", "left", -.2), frames=2))


def test_an_opened_hand_may_close_on_the_tooth_after_touching_the_edge():
    live = Live()
    live.show(cupped(bend=0)); live.show(cupped(bend=0, dx=-.4), frames=20)
    assert live.show(cupped())[-1]


def test_right_hand_alone_never_shows_or_moves_the_tooth_hand_when_misread():
    live = Live()
    right = lambda name, kind="fist": named(kind, name, .15, .84 if name == "left" else .95)
    for detection in [right("right", "open")]*10 + [right("right")]*10 + [None]*9 + [right("left")]*8 + [right("right")]*5:
        live.show(*([detection] if detection else []), frames=1)
        assert "grip" not in live.feedback
    assert live.feedback["phase"] == "moving_tool"


def test_opening_the_hand_does_not_twist_the_tooth_it_lets_go():
    live = Live()
    live.show(cupped(bend=0)); live.show(cupped())
    live.show(cupped(about((0,1,0), 40)), frames=30)
    before = rotation.from_specimen(**live.session["rotation"])
    # The palm turns 12 degrees while the fingers open.
    for i in range(1, 7):
        live.show(cupped(about((0,1,0), 40 + 2*i), bend=80 - 13*i), frames=1)
    assert not live.show(cupped(about((0,1,0), 52), bend=0), frames=12)[-1]
    assert apart(rotation.from_specimen(**live.session["rotation"]), before) < 4


def test_trembling_hand_keeps_the_tooth_still():
    live = Live()
    live.show(cupped(bend=0)); live.show(cupped(), frames=20)
    before = rotation.from_specimen(**live.session["rotation"])
    for i in range(60):
        live.show(cupped(about((.6,.64,.48), .8 * (-1)**i)), frames=1)
        assert apart(rotation.from_specimen(**live.session["rotation"]), before) < .8


def test_changing_the_instrument_or_layer_does_not_drop_the_tooth(engine):
    frame(engine, [left()]); frame(engine, [left("fist")])
    for action, payload in [("tool", {"tool": "mirror"}), ("layer", {"layer": "dentin"})]:
        send(engine, action, payload)
        before = drawn(engine)
        frame(engine, [left("fist", turn=about((0,1,0), 30))])
        assert engine.state["hand_control"]["grip"]["held"] and apart(drawn(engine), before) < .01


def test_fist_holds_the_instrument_even_with_the_pointer_over_the_interface(engine):
    send(engine, "tool", {"tool": "mirror"}); send(engine, "pointer_zone", {"zone": "ui"})
    start = engine.state["session"]["tool_position"]["x"]
    frame(engine, [hand("right")]); frame(engine, [hand("right", "pinch")]); frame(engine, [hand("right", "pinch", x=.8)])
    assert engine.state["session"]["tool_position"]["x"] == start  # A pinch there is a click.
    frame(engine, [hand("right")]); frame(engine, [hand("right", "fist")]); frame(engine, [hand("right", "fist", x=.8)])
    assert engine.state["session"]["tool_position"]["x"] > start + .1
