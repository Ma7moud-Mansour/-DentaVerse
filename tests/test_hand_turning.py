"""The held instrument follows the whole palm in 3D. A rigid synthetic hand is turned and projected
the way the camera sees it; this checks the geometry, not how well a real hand is recognised."""
import json
import math
import random
from pathlib import Path

import pytest

from backend import rotation
from backend.hand_control import HandControl
from backend.hands import HandTracker, validate_hands

RAW = json.loads((Path(__file__).parent / "fixtures/hands-synthetic.json").read_text())
ASPECT, STEP = 4/3, 1/30
AXES = {"tip forward/back": (1,0,0), "flip palm/back": (0,1,0), "twist": (0,0,1)}


def turn(q, v):
    return rotation.multiply(rotation.multiply(q, (*v, 0.0)), rotation.inverse(q))[:3]


def model(kind):
    """Fixture hand in metres around the palm centre: x right, y up, z toward its owner."""
    p = [(q["x"]*ASPECT, -q["y"], q["z"]*ASPECT) for q in RAW[kind]]
    c = [sum(p[i][k] for i in (0,5,9,13,17))/5 for k in range(3)]
    scale = .09 / math.dist(p[0], p[9])
    return [tuple((v[k]-c[k])*scale for k in range(3)) for v in p]


def see(kind, q=rotation.IDENTITY, distance=.6, world=True, noise=None):
    points = [turn(q, v) for v in model(kind)]
    if noise:
        points = [tuple(c + noise.gauss(0, .0015) for c in v) for v in points]
    f = 1.2
    landmarks = [{"x": .5 + f*x/(distance+z)/ASPECT, "y": .5 - f*y/(distance+z), "z": f*z/distance/ASPECT} for x,y,z in points]
    return {"handedness": "right", "score": .99, "landmarks": landmarks, "world": [(x,-y,z) for x,y,z in points] if world else None}


class Rig:
    def __init__(self, start=None):
        self.now = 0.0
        self.tracker, self.control = HandTracker(), HandControl(clock=lambda: self.now)
        self.session = {"tool": "explorer", "rotation": {"yaw":0,"pitch":0,"roll":0}, "zoom": 1, "hand_response": .55,
            "tool_position": {"x":0,"y":0,"z":0}, "tool_rotation": start or {"yaw":0,"pitch":0,"roll":0}}

    def show(self, detection, frames=1):
        for _ in range(frames):
            self.now += STEP
            hands = validate_hands(self.tracker.update([detection] if detection else [], self.now, ASPECT))
            actions, self.feedback = self.control.step(self.session, hands, "right", "same", ASPECT)
            for kind, payload in actions:
                assert kind == "move_tool"
                for key, value in payload.items():
                    self.session["tool_position" if key in "xyz" else "tool_rotation"][key] = value

    def grab(self, q=rotation.IDENTITY, **options):
        self.show(see("open", q, **options), 12)
        self.show(see("fist", q, **options), 12)
        assert self.feedback["phase"] == "moving_tool"

    @property
    def turned(self):
        return rotation.from_angles(**self.session["tool_rotation"])


def apart(a, b):
    return math.degrees(math.hypot(*rotation.to_vector(rotation.multiply(a, rotation.inverse(b)))))


def about(axis, degrees):
    return rotation.from_vector([v*math.radians(degrees) for v in axis])


@pytest.mark.parametrize("world", [True, False])
@pytest.mark.parametrize("axis", AXES.values(), ids=AXES)
@pytest.mark.parametrize("sign", [1, -1])
def test_instrument_turns_with_the_palm_all_the_way_over(axis, sign, world):
    rig = Rig(); rig.grab(world=world)
    for degrees in range(0, 181, 4):
        rig.show(see("fist", about(axis, sign*degrees), world=world))
        if degrees == 92:
            assert apart(rig.turned, rotation.IDENTITY) > 60  # Following, not jumping at the end.
    rig.show(see("fist", about(axis, sign*180), world=world), 20)
    assert apart(rig.turned, about(axis, sign*180)) < (3 if world else 12)


def test_turn_adds_to_the_current_pose_and_a_new_grab_does_not_jump():
    start = {"yaw": 40, "pitch": -25, "roll": 70}
    rig = Rig(dict(start)); tilted = about((0,1,0), 50)
    rig.grab(tilted); rig.show(see("fist", tilted), 5)
    assert apart(rig.turned, rotation.from_angles(**start)) < .5
    goal = about((1,0,0), 60)
    for i in range(1, 16):
        rig.show(see("fist", rotation.multiply(about((1,0,0), 4*i), tilted)))
    rig.show(see("fist", rotation.multiply(goal, tilted)), 20)
    assert apart(rig.turned, rotation.multiply(goal, rotation.from_angles(**start))) < 2


@pytest.mark.parametrize("axis", AXES.values(), ids=AXES)
def test_turning_in_place_does_not_read_as_depth(axis):
    rig = Rig(); rig.grab()
    for degrees in range(0, 181, 4):
        rig.show(see("fist", about(axis, degrees)))
        assert abs(rig.session["tool_position"]["z"]) < .2


def test_moving_toward_the_screen_moves_the_instrument_into_the_scene():
    rig = Rig(); rig.grab()
    for i in range(16):
        rig.show(see("fist", distance=.6-.01*i))
    rig.show(see("fist", distance=.45), 15)
    assert rig.session["tool_position"]["z"] < -.4
    assert apart(rig.turned, rotation.IDENTITY) < 1


def test_still_hand_with_jitter_stays_calm():
    rig, noise = Rig(), random.Random(4)
    rig.grab(); worst, previous = 0, None
    for _ in range(150):
        rig.show(see("fist", noise=noise))
        if previous: worst = max(worst, apart(rig.turned, previous))
        previous = rig.turned
    assert worst < 1.5


def test_single_frame_front_back_misread_is_ignored():
    rig = Rig(); rig.grab()
    rig.show(see("fist", about((0,1,0), 180)))
    assert apart(rig.turned, rotation.IDENTITY) < 1
    rig.show(see("fist"), 3)
    assert apart(rig.turned, rotation.IDENTITY) < 1


def test_loose_pinch_keeps_the_instrument_but_opening_releases_it():
    rig = Rig(); rig.show(see("open"), 12); rig.show(see("pinch"), 12)
    assert rig.feedback["phase"] == "moving_tool"
    session, tracked = rig.session, rig.tracker.update([see("pinch")], rig.now+STEP, ASPECT)
    loose = {**tracked[0], "gesture": "neutral", "pinch_ratio": .55}
    for _ in range(20):
        rig.now += STEP
        _, feedback = rig.control.step(session, [loose], "right", "same", ASPECT)
        assert feedback["phase"] == "moving_tool"
    _, feedback = rig.control.step(session, [{**loose, "pinch_ratio": .9}], "right", "same", ASPECT)
    assert feedback["phase"] != "moving_tool"


@pytest.mark.parametrize("value", [[0,0,0], [0,0,0,2], [0,0,0,0], [0,0,0,float("nan")], "up"])
def test_invalid_orientation_is_rejected(value):
    hand = HandTracker().update([see("open")], 0, ASPECT)[0]
    with pytest.raises(ValueError):
        validate_hands([{**hand, "orientation": value}])


def test_angles_round_trip_including_straight_up():
    rng = random.Random(1)
    for q in [about((1,0,0), 90), about((1,0,0), -90)] + [rotation.normalized([rng.gauss(0,1) for _ in range(4)]) for _ in range(300)]:
        assert apart(rotation.from_angles(**rotation.to_angles(q)), q) < .2
