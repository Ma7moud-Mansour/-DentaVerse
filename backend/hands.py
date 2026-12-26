"""Two-hand identity, finger features and debounced signals; independent of CV."""
import math
from itertools import permutations

from backend import rotation

SIDES = ("left", "right")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
# A hand missed for one or two camera frames is a detector blink, not a new hand.
MISSED_HAND_GRACE = 0.18
WRONG_SIDE = -.3  # About a third of a second of confident disagreement.
IMPOSSIBLE_TURN = math.radians(1500)  # Per second; faster than a wrist, so a misread.
GESTURES = {"stabilizing", "open_palm", "fist", "pinch", "neutral", "partial"}
CONNECTIONS = [(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),
    (9,13),(13,14),(14,15),(15,16),(13,17),(0,17),(17,18),(18,19),(19,20)]


def angle(a, b, c):
    u, v = [x-y for x,y in zip(a,b)], [x-y for x,y in zip(c,b)]
    norm = math.sqrt(sum(x*x for x in u) * sum(x*x for x in v))
    if norm < 1e-12:
        return 0.0
    return math.degrees(math.acos(max(-1, min(1, sum(x*y for x,y in zip(u,v)) / norm))))


def finger_features(points):
    states = {}
    states["thumb"] = angle(points[1],points[2],points[3]) > 145 and angle(points[2],points[3],points[4]) > 150 and math.dist(points[4],points[17]) > 1.1 * math.dist(points[3],points[17])
    for name, mcp in zip(FINGERS[1:], (5,9,13,17)):
        length = sum(math.dist(points[i], points[i+1]) for i in (mcp,mcp+1,mcp+2))
        straightness = math.dist(points[mcp], points[mcp+3]) / max(length, 1e-6)
        states[name] = angle(points[mcp],points[mcp+1],points[mcp+2]) > 140 and angle(points[mcp+1],points[mcp+2],points[mcp+3]) > 130 and straightness > 0.85 and math.dist(points[mcp+3],points[0]) > 1.04 * math.dist(points[mcp+1],points[0])
    width = max(math.dist(points[5], points[17]), 1e-6)
    return states, min(10.0, math.dist(points[4], points[8]) / width)


def palm_orientation(points):
    """Turn of the whole palm from its bones, or None while they are degenerate.

    Points use display axes (x right, y down, z away from the camera). Scene axes describe the hand
    as its owner sees it: x right, y up, z back toward them.
    """
    p = [(x, -y, z) for x, y, z in (points[i] for i in (0, 5, 9, 13, 17))]
    along = [sum(k[i] for k in p[1:]) / 4 - p[0][i] for i in range(3)]  # Wrist to knuckles.
    across = [p[4][i] - p[1][i] for i in range(3)]  # Index to little finger.
    def cross(a, b):
        return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    def unit(v):
        size = math.hypot(*v)
        return [c / size for c in v] if size > 1e-9 else None
    y, z = unit(along), unit(cross(along, across))
    if y is None or z is None:
        return None
    return rotation.from_axes(cross(y, z), y, z)


PALM_LENGTH = .09  # Metres from wrist to middle knuckle; every hand is drawn at this size.


def hand_shape(points, orientation):
    """Joint positions in the palm's own frame, so finger pose and palm turn are smoothed apart."""
    centre = [sum(points[i][k] for i in (0, 5, 9, 13, 17)) / 5 for k in range(3)]
    size = math.dist(points[0], points[9])
    if orientation is None or size < 1e-9:
        return None
    back = rotation.inverse(orientation)
    shape = []
    for x, y, z in points:
        v = [(x-centre[0])*PALM_LENGTH/size, -(y-centre[1])*PALM_LENGTH/size, (z-centre[2])*PALM_LENGTH/size]
        shape.append(rotation.multiply(rotation.multiply(back, (*v, 0.0)), orientation)[:3])
    return shape


def smooth_orientation(previous, raw, dt):
    """One Euro style filter: calm while the hand is still, quick while it turns.

    Returns the track state {q, rate, skipped}. Speed is averaged as a direction, so jitter that
    goes back and forth cancels out instead of opening the filter.
    """
    if raw is None:
        return previous
    if previous is None:
        return {"q": raw, "rate": (0.0, 0.0, 0.0), "skipped": 0}
    turn = rotation.to_vector(rotation.multiply(raw, rotation.inverse(previous["q"])))
    if math.hypot(*turn) > IMPOSSIBLE_TURN * dt and previous["skipped"] < 2:
        return {**previous, "skipped": previous["skipped"] + 1}  # A one-frame front/back misread.
    ease = 1 - math.exp(-dt / .1)
    rate = tuple(r + ease * (t / dt - r) for r, t in zip(previous["rate"], turn))
    weight = 1 - math.exp(-dt * 2 * math.pi * (1.2 + .9 * math.hypot(*rate)))
    step = rotation.from_vector([v * weight for v in turn])
    return {"q": rotation.normalized(rotation.multiply(step, previous["q"])), "rate": rate, "skipped": 0}


def apparent_size(points, world, aspect):
    """Palm size in the image, corrected for tilt: turning a hand must not read as moving it away."""
    pairs = ((5, 17), (0, 9), (0, 5), (0, 17))
    def flat(i, j):
        return math.hypot((points[i]["x"]-points[j]["x"])*aspect, points[i]["y"]-points[j]["y"])
    def solid(i, j):
        return math.hypot((points[i]["x"]-points[j]["x"])*aspect, points[i]["y"]-points[j]["y"], (points[i]["z"]-points[j]["z"])*aspect)
    if world:
        # Image units per metre, fitted on the lengths that are visible at this angle.
        seen = [(flat(i, j), math.dist(world[i][:2], world[j][:2])) for i, j in pairs]
        scale = sum(a*b for a, b in seen) / max(sum(b*b for _, b in seen), 1e-9)
        return min(5.0, scale * (math.dist(world[5], world[17]) + math.dist(world[0], world[9])) / 2)
    return min(5.0, (solid(5, 17) + solid(0, 9)) / 2)


def side_evidence(previous, agrees, score, dt):
    """Running left/right vote for a track; a long-settled hand needs over a second of disagreement."""
    vote = max(0.0, score - .5) * 2 * min(dt, .1)
    return max(-1.0, min(.8, previous + (vote if agrees else -vote)))


class HandTracker:
    def __init__(self):
        self.tracks = {}

    def reset(self):
        self.tracks.clear()

    def update(self, detections, now, aspect=4/3):
        """Detections use display coordinates; world points, in the same axes, retain metric geometry."""
        detections = detections[:2]
        self.tracks = {side: t for side, t in self.tracks.items()
                       if not t.get("missed") or now - t["time"] <= MISSED_HAND_GRACE}
        # A hand first seen under the wrong name (common while it enters the picture) used to keep it
        # for good. Once the camera clearly disagrees, start over; the hand must open to take hold.
        # When the camera gives both hands the same name, one of them is simply kept.
        votes = [t["evidence"] for t in self.tracks.values()]
        if votes and min(votes) < WRONG_SIDE and (len(votes) == 1 or max(votes) < 0):
            self.tracks.clear()
        if not detections:
            for track in self.tracks.values():
                track["missed"] = True
            return []
        # Assign distinct identities, preserving continuity when model output order changes.
        def cost(order):
            total = 0.0
            for detection, side in zip(detections, order):
                total += (0 if detection["handedness"] == side else 0.45 * max(0, (detection["score"] - 0.5) * 2))
                previous = self.tracks.get(side)
                if previous and now - previous["time"] < 0.5:
                    wrist = detection["landmarks"][0]
                    total += 2 * min(0.4, math.dist((wrist["x"] * aspect, wrist["y"]), previous["wrist"]))
                elif self.tracks:
                    total += 0.7
            return total
        order = min(permutations(SIDES, len(detections)), key=cost)
        updated, results = {}, []
        for detection, side in zip(detections, order):
            points = detection["landmarks"]
            previous = self.tracks.get(side)
            wrist = (points[0]["x"] * aspect, points[0]["y"])
            if previous and (now - previous["time"] > 0.5 or math.dist(wrist, previous["wrist"]) > 0.4):
                previous = None
            geometry = detection.get("world") or [(p["x"] * aspect, p["y"], p["z"] * aspect) for p in points]
            fingers, pinch_ratio = finger_features(geometry)
            in_frame = all(0.01 < points[i]["x"] < 0.99 and 0.01 < points[i]["y"] < 0.99 for i in (0,4,5,8,9,12,13,16,17,20))
            pinch = in_frame and pinch_ratio < (0.42 if previous and previous["pinch"] and any(fingers[name] for name in FINGERS[1:]) else 0.28)
            raw = "partial" if not in_frame else "pinch" if pinch else "fist" if not any(fingers[name] for name in FINGERS[1:]) else "open_palm" if all(fingers[name] for name in FINGERS[1:]) else "neutral"
            candidate = raw
            since, samples = now, 1
            stable = "partial" if not in_frame else "stabilizing"
            whole_since = previous["whole_since"] if previous and in_frame and previous["whole_since"] is not None else now if in_frame else None
            if previous:
                stable = previous["stable"]
                if previous["candidate"] == raw:
                    since, samples = previous["since"], previous["samples"] + 1
                if raw == "partial" or samples >= 3 and now - since >= 0.12:
                    stable = raw
                elif stable == "partial" and in_frame and now - whole_since >= .12:
                    stable = raw  # Fully back, even if its gesture is still changing.
            center = {axis: sum(points[i][axis] for i in (0,5,9,13,17)) / 5 for axis in ("x", "y")}
            palm_span = apparent_size(points, detection.get("world"), aspect)
            raw_turn = palm_orientation(geometry)
            turning = smooth_orientation(previous and previous["turning"], raw_turn, max(.001, now-previous["time"]) if previous else 0)
            shape = hand_shape(geometry, raw_turn)
            if previous and previous["shape"]:
                if shape is None or turning["skipped"]:
                    shape = previous["shape"]
                else:
                    ease = 1 - math.exp(-max(.001, now-previous["time"]) / .05)
                    shape = [tuple(a + ease*(b-a) for a, b in zip(old, new)) for old, new in zip(previous["shape"], shape)]
            roll = math.degrees(math.atan2((points[9]["x"] - points[0]["x"]) * aspect, points[0]["y"] - points[9]["y"]))
            motion = {"x": 0.0, "y": 0.0, "roll": 0.0}
            if previous and in_frame:
                dt = max(.001, now-previous["time"])
                speed = math.hypot((center["x"]-previous["center"]["x"])*aspect, center["y"]-previous["center"]["y"])/dt
                # Stronger jitter suppression while still; follow intentional motion quickly.
                weight = 1 - math.exp(-dt / (.085/(1+min(speed,4)*4)))
                depth_weight = 1-math.exp(-dt/.09)
                palm_span = previous["palm_span"]+depth_weight*(palm_span-previous["palm_span"])
                center = {axis: previous["center"][axis] + weight * (center[axis] - previous["center"][axis]) for axis in ("x", "y")}
                delta_roll = (roll - previous["roll"] + 180) % 360 - 180
                filtered_roll = previous["roll"] + weight * delta_roll
                motion = {"x": center["x"] - previous["center"]["x"], "y": center["y"] - previous["center"]["y"], "roll": weight * delta_roll}
                roll = (filtered_roll + 180) % 360 - 180
            # A closed hand is often mislabelled, so it never loses its name in the middle of a grab.
            evidence = previous["evidence"] if previous else 0.0
            if raw not in {"fist", "pinch"} or detection["handedness"] == side:
                evidence = side_evidence(evidence, detection["handedness"] == side, detection["score"], now-previous["time"] if previous else 0)
            updated[side] = dict(evidence=evidence, time=now, wrist=wrist, pinch=pinch, candidate=candidate, since=since, samples=samples,
                stable=stable, whole_since=whole_since, center=center, roll=roll, palm_span=palm_span, turning=turning, shape=shape)
            results.append({"id": side, "handedness": side, "score": round(detection["score"] if detection["handedness"] == side else 1 - detection["score"], 4),
                "landmarks": points, "gesture": stable, "fingers": fingers, "extended_fingers": sum(fingers.values()),
                "pinch_ratio": round(pinch_ratio, 4), "in_frame": in_frame, "center": {k: round(v,6) for k,v in center.items()},
                "roll": round(roll,3), "palm_span": round(palm_span,6), "motion": {k: round(v,6) for k,v in motion.items()}})
            if turning:
                results[-1]["orientation"] = [round(v, 5) for v in turning["q"]]
            if shape:
                results[-1]["shape"] = [round(max(-.5, min(.5, v)), 4) for joint in shape for v in joint]
        for side, track in self.tracks.items():
            if side not in updated:
                updated[side] = {**track, "missed": True}
        self.tracks = updated
        return sorted(results, key=lambda hand: hand["id"])


def validate_hands(hands):
    if not isinstance(hands, list) or len(hands) > 2:
        raise ValueError("Expected at most two tracked hands")
    def number(value, lower, upper):
        if type(value) not in (int,float) or not math.isfinite(value) or not lower <= value <= upper:
            raise ValueError("Invalid hand feature number")
        return value
    result, seen = [], set()
    for hand in hands:
        if not isinstance(hand, dict) or hand.get("id") not in SIDES or hand["id"] in seen:
            raise ValueError("Hand identities must be distinct left/right")
        seen.add(hand["id"])
        points, fingers = hand.get("landmarks"), hand.get("fingers")
        if not isinstance(points, list) or len(points) != 21:
            raise ValueError("Each hand needs 21 landmarks")
        landmarks = [{"x": number(p["x"],-2,3), "y": number(p["y"],-2,3), "z": number(p["z"],-2,2)} for p in points]
        if not isinstance(fingers, dict) or set(fingers) != set(FINGERS) or any(type(v) is not bool for v in fingers.values()):
            raise ValueError("Invalid finger state")
        if hand.get("gesture") not in GESTURES or type(hand.get("in_frame")) is not bool:
            raise ValueError("Invalid hand gesture")
        if type(hand.get("extended_fingers")) is not int or hand["extended_fingers"] != sum(fingers.values()):
            raise ValueError("Invalid finger count")
        center, motion = hand.get("center",{}), hand.get("motion",{})
        result.append({"id": hand["id"], "handedness": hand["id"], "score": number(hand.get("score"),0,1),
            "landmarks": landmarks, "gesture": hand["gesture"], "fingers": fingers, "extended_fingers": hand["extended_fingers"],
            "in_frame": hand["in_frame"], "pinch_ratio": number(hand.get("pinch_ratio"),0,10), "roll": number(hand.get("roll"),-180,180),
            "center": {k: number(center.get(k),-2,3) for k in ("x","y")},
            "motion": {k: number(motion.get(k),-180 if k == "roll" else -5,180 if k == "roll" else 5) for k in ("x","y","roll")}})
        if "palm_span" in hand:
            result[-1]["palm_span"] = number(hand["palm_span"],0,5)
        if "orientation" in hand:
            turn = hand["orientation"]
            if not isinstance(turn, list) or len(turn) != 4 or abs(math.hypot(*(number(v,-1.01,1.01) for v in turn)) - 1) > .01:
                raise ValueError("Invalid hand orientation")
            result[-1]["orientation"] = turn
        if "shape" in hand:
            if not isinstance(hand["shape"], list) or len(hand["shape"]) != 63:
                raise ValueError("Invalid hand shape")
            result[-1]["shape"] = [number(v,-.5,.5) for v in hand["shape"]]
    return result
