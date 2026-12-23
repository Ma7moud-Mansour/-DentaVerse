import math

from backend.airdraw import AirDraw, DRAW_NAMES, pointing

ASPECT = 4 / 3


def hand(tip, point=True, side="right", in_frame=True, span=0.12):
    """A right hand whose index tip is at `tip`; pointing means only the index finger is extended."""
    x, y = tip
    landmarks = [{"x": x, "y": y + 0.15, "z": 0.0} for _ in range(21)]
    landmarks[8] = {"x": x, "y": y, "z": 0.0}
    fingers = {"thumb": False, "index": point, "middle": not point, "ring": not point, "pinky": not point}
    return {"id": side, "in_frame": in_frame, "fingers": fingers, "pinch_ratio": 1.2, "palm_span": span,
            "landmarks": landmarks, "gesture": "neutral"}


def drive(draw, path, t0=0.0, dt=1 / 30, context=("s", 1)):
    """Point, trace `path` with the index tip, then relax. Returns the finished events."""
    events, t = [], t0
    for _ in range(6):  # hold the pointing pose before moving: pen down
        events.append(draw.update([hand(path[0])], t, context, aspect=ASPECT)); t += dt
    for p in path:
        events.append(draw.update([hand(p)], t, context, aspect=ASPECT)); t += dt
    for _ in range(12):  # relax the hand: pen up
        events.append(draw.update([hand(path[-1], point=False)], t, context, aspect=ASPECT)); t += dt
    return [e for e in events if e], t


def polyline(corners, steps=14):
    out = []
    for a, b in zip(corners, corners[1:]):
        out += [(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps) for i in range(steps)]
    return out + [corners[-1]]


def circle(cx=.5, cy=.45, r=.15, jitter=0.0, n=48):
    return [(cx + r * math.cos(i * math.tau / n) + jitter * math.sin(i * 7), cy + r * math.sin(i * math.tau / n)) for i in range(n + 1)]


def test_pointing_pose_requires_only_index_extended():
    assert pointing(hand((.5, .5)))
    assert not pointing(hand((.5, .5), point=False))
    assert not pointing(hand((.5, .5), in_frame=False))


def test_circle_v_and_z_are_recognized_with_dollarpy():
    shapes = {
        "circle": circle(),
        "V": polyline([(.35, .3), (.5, .6), (.65, .3)]),
        "Z": polyline([(.35, .3), (.65, .3), (.35, .6), (.65, .6)]),
    }
    for name, path in shapes.items():
        events, _ = drive(AirDraw(), path)
        assert len(events) == 1, name
        assert events[0]["accepted"] is True, events[0]
        assert events[0]["name"] == name
        assert events[0]["method"] == "DollarPy" and events[0]["kind"] == "air_draw"
        assert events[0]["score"] >= AirDraw.THRESHOLD


def test_sloppy_circle_still_matches():
    events, _ = drive(AirDraw(), circle(r=.13, jitter=.012))
    assert events[0]["accepted"] and events[0]["name"] == "circle"


def test_straight_line_is_refused_instead_of_forced_into_a_command():
    for path in (polyline([(.3, .45), (.7, .45)]), polyline([(.35, .6), (.5, .3), (.65, .6)])):
        events, _ = drive(AirDraw(), path)
        assert len(events) == 1 and events[0]["accepted"] is False
        assert events[0]["name"] is None


def test_tiny_point_without_drawing_is_silent():
    events, _ = drive(AirDraw(), [(.5 + .002 * i, .5) for i in range(10)])
    assert events == []


def test_cooldown_blocks_an_immediate_second_stroke_then_recovers():
    draw = AirDraw()
    events, t = drive(draw, circle())
    assert events[0]["accepted"]
    fired = draw.last_fire
    for i in range(8):  # pointing again inside the cooldown must not put the pen down
        draw.update([hand((.5, .5))], fired + 0.1 + i / 30, ("s", 1), aspect=ASPECT)
    assert not draw.down
    events, _ = drive(draw, circle(), t0=fired + AirDraw.COOLDOWN + 0.2)
    assert events and events[0]["accepted"] and events[0]["name"] == "circle"


def test_teaching_records_a_shape_instead_of_classifying_it():
    draw = AirDraw()
    draw.arm_record("V")
    assert draw.feedback["phase"] == "recording" and draw.feedback["recording"] == "V"
    events, _ = drive(draw, polyline([(.35, .3), (.5, .6), (.65, .3)]))
    assert events[0]["record"] == "V" and len(events[0]["points"]) > 20
    assert draw.record_name is None


def test_learned_shapes_are_used_and_reported():
    draw = AirDraw()
    learned = [[x * ASPECT, y] for x, y in polyline([(.35, .3), (.5, .62), (.66, .28)])]
    draw.learn([{"name": "V", "points": learned}, {"name": "unknown", "points": learned}])
    assert [name for name, _ in draw.learned] == ["V"]
    events, _ = drive(draw, polyline([(.35, .3), (.5, .6), (.65, .3)]))
    assert events[0]["name"] == "V" and events[0]["template_origin"] == "user_taught"


def test_context_change_discards_a_half_drawn_stroke():
    draw = AirDraw()
    t = 0.0
    for p in [circle()[0]] * 6 + circle()[:20]:
        draw.update([hand(p)], t, ("s", 1), aspect=ASPECT); t += 1 / 30
    assert draw.down
    draw.update([hand(circle()[20])], t, ("s", 2), aspect=ASPECT)
    assert draw.points == [] or len(draw.points) <= 1


def test_disabled_reports_off_and_ignores_input():
    draw = AirDraw()
    assert draw.update([hand((.5, .5))], 0, ("s", 1), enabled=False) is None
    assert draw.feedback["phase"] == "off"


def test_trail_is_reported_in_display_coordinates_while_drawing():
    draw = AirDraw()
    t = 0.0
    for p in [(.4, .4)] * 6 + [(.4 + i * .01, .4) for i in range(10)]:
        draw.update([hand(p)], t, ("s", 1), aspect=ASPECT); t += 1 / 30
    assert draw.feedback["phase"] == "drawing"
    assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in draw.feedback["trail"])


def test_each_class_is_scored_and_the_margin_is_reported():
    draw = AirDraw()
    scores = draw.class_scores([(x * ASPECT, y) for x, y in circle()])
    assert {"circle", "V", "Z", "line", "caret"} <= set(scores)
    name, score, margin = draw.classify([(x * ASPECT, y) for x, y in circle()])
    assert name == "circle" and score == max(scores.values()) and margin >= AirDraw.MARGIN


def test_names_are_the_documented_commands():
    assert set(DRAW_NAMES) == {"circle", "V", "Z"}


def test_slow_air_letter_and_timeout():
    path = polyline([(.35, .3), (.65, .3), (.35, .6), (.65, .6)])
    events, _ = drive(AirDraw(), path, dt=.18)
    assert len(events) == 1 and events[0]["accepted"] and events[0]["name"] == "Z"
    draw = AirDraw()
    for i in range(103):
        result = draw.update([hand((.5, .5))], i / 10, ("s", 1))
    assert draw.down and result is None
    assert not draw.update([hand((.5, .5))], 10.3, ("s", 1))["accepted"]
    assert draw.feedback["result"] == "too_long"
