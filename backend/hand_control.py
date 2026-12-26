"""Clutched hand-to-scene bindings. Landmarks stay in the vision preview."""
import math
import time

from collections import deque

from backend import rotation

# A held grab freezes (it never moves) through these short sensor blinks and then continues from
# the hand's new position. A longer loss, or a clearly open hand, still releases it.
LOSS_GRACE = 0.18  # The hand is missing, partial or restabilizing.
GRIP_GRACE = 0.12  # The hand is visible but reads as neither gripping nor clearly open.
OPEN_FOR = 0.1  # An opened hand lets go of the tooth after this long, not on one stray frame.
TOOTH_GRACE = 0.25  # The same while a virtual hand holds the tooth; turning it hides more fingers.
# With the virtual hand, a grab survives a longer loss, and a hand that comes back still closed simply
# goes on. Nothing moves meanwhile, so waiting costs nothing and reopening the hand is not needed.
NATURAL_LOSS = 0.6
RESUME_WITHIN = 2.0
LET_GO_LOOKBACK = 0.12  # Opening the fingers turns the palm; go back to just before it began.
STILL_TURN = math.radians(1.0)  # Tremor below this does not turn a held object.
PINCH_GRACE = 0.27  # Two hands may start a zoom pinch this far apart.


def clamp(value, low, high):
    return round(max(low, min(high, value)), 5)


def deadzone(value, limit):
    return math.copysign(max(0, abs(value) - limit), value)


def follow(value, target, slack):
    """Follow only the part of a movement beyond the slack: steady at rest, without a jump."""
    return value + deadzone(target - value, slack)


def follow_turn(turn, target, slack=STILL_TURN):
    step = rotation.to_vector(rotation.multiply(target, rotation.inverse(turn)))
    angle = math.hypot(*step)
    if angle <= slack:
        return turn
    if angle >= 3 * slack:
        return target  # A real turn is followed exactly.
    return rotation.normalized(rotation.multiply(rotation.from_vector([v * 1.5*(angle-slack)/angle for v in step]), turn))


def palm_span(hand, aspect):
    # Apparent palm size supplies RELATIVE depth on a monocular camera, not cm.
    points = hand["landmarks"]
    def distance(a, b):
        return math.hypot((points[a]["x"]-points[b]["x"])*aspect, points[a]["y"]-points[b]["y"])
    return max(0.025, hand.get("palm_span", (distance(5, 17)+distance(0, 9))/2))


def palm_turn(hand):
    """How the whole palm is turned. Sources without it still supply the turn seen in the image."""
    if "orientation" in hand:
        return tuple(hand["orientation"])
    return rotation.from_angles(0, 0, -hand["roll"])  # Image roll is clockwise, scene roll is not.


def tilt(value, start):
    """Moving and dragging stop at 80 degrees, but never pull back a tooth already held further round."""
    return clamp(value, min(-80, start), max(80, start))


# Virtual hand: where a comfortable resting hand must be in the image to reach the tooth, and how
# far the drawn hand travels (scene units per image width/height). The tooth is about 3 units tall.
# There is only one thing to hold, so "near" is generous: closing the hand almost anywhere takes it.
REACH_X, REACH_Y, REACH_NEAR = {"left": .3, "right": .7}, .55, 2.6


def reach(hand, side, aspect):
    """Where the virtual hand is drawn, relative to the tooth."""
    x, y = (hand["center"]["x"]-REACH_X[side])*5.5, -(hand["center"]["y"]-REACH_Y)*4.2
    z = 2.2*math.log(palm_span(hand, aspect)/.17)  # Reaching toward the screen goes deeper.
    return {"side": side, "x": clamp(x,-3,3), "y": clamp(y,-2.5,2.5), "z": clamp(-z,-1,1),
            "near": math.hypot(x, y) < REACH_NEAR, "held": False}


def leaving(hand):
    """Fingertips cut off by the edge of the picture, or only just back, while the palm is in it."""
    return hand["gesture"] != "stabilizing" and (not hand["in_frame"] or hand["gesture"] == "partial") and all(0 < hand["center"][k] < 1 for k in ("x", "y"))


def grasping(hand):
    """Fingers curled around the tooth. A pinch with the other fingers out is the zoom gesture."""
    return hand["gesture"] in {"fist", "pinch"} and hand["extended_fingers"] <= 1


def fingers_along(hand):
    """How many fingers are folded toward the palm and how many are straight, or None without a 3D pose.

    A hand holding something is often bent only at the knuckles, so each finger alone looks extended.
    What matters is whether it still points on from the palm. Joints are in the palm's own frame.
    """
    shape = hand.get("shape")
    if not shape:
        return None
    joints = [shape[i:i+3] for i in range(0, 63, 3)]
    reach_out = []
    for k in (5, 9, 13, 17):
        length = sum(math.dist(joints[i], joints[i+1]) for i in (k, k+1, k+2))
        reach_out.append((joints[k+3][1]-joints[k][1]) / max(length, 1e-6))
    return sum(v < .55 for v in reach_out), sum(v > .75 for v in reach_out)


def wrapped(hand):
    """Closed around the tooth, whether as a fist or bent only at the knuckles."""
    along = fingers_along(hand)
    return along[0] >= 3 if along else grasping(hand)


def flat_open(hand):
    along = fingers_along(hand)
    return along[1] >= 3 and hand["pinch_ratio"] > .42 if along else clearly_open(hand)


def clearly_open(hand):
    return hand["extended_fingers"] >= 3 and hand["pinch_ratio"] > .6


def gripping(hand):
    return hand["gesture"] == "fist" and hand["extended_fingers"] <= 1 or hand["gesture"] == "pinch" and hand["pinch_ratio"] <= .42


class HandControl:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.now = clock()
        self._seen_at = {"left": -math.inf, "right": -math.inf}
        self._grip_at = {"left": -math.inf, "right": -math.inf}
        self._closed_at = {"left": -math.inf, "right": -math.inf}  # Last read as anything but open.
        self._held_at = {"left": -math.inf, "right": -math.inf}  # Last holding something (virtual hand).
        self._trail = {"left": deque(maxlen=30), "right": deque(maxlen=30)}  # Recent results of a hold.
        self._loss_grace = LOSS_GRACE
        self._missed = set()
        self.reset()

    def _recently_seen(self, side):
        return self.now - self._seen_at[side] <= self._loss_grace

    def _forget(self, side):
        self.armed.discard(side)
        self.dual_anchors.pop(side, None)
        if self.zoom_anchor or self.anchor and side in self.anchor["owners"]:
            context = self.context
            self.reset(require_all=bool(self.zoom_anchor) or self.anchor["mode"] == "zoom")
            self.context = context

    def _blinking(self, side, hand, grace=GRIP_GRACE):
        """True while a grab by this hand should freeze instead of being released."""
        if hand is None:
            return self._recently_seen(side)
        return not gripping(hand) and not clearly_open(hand) and self.now - self._grip_at[side] <= grace

    def reset(self, require_all=False):
        self.context = None
        self.armed = set()
        self.anchor = None
        self.needs_release = True
        self.release_all = require_all
        self.dual_anchors = {}
        self.zoom_anchor = None
        self._pinch_at = {"left": -math.inf, "right": -math.inf}

    @staticmethod
    def feedback(phase, message, hands=()):
        return {"phase": phase, "message": message, "hands": list(hands)}

    def step(self, session, hands, preferred, context, aspect=4/3):
        # Zoom (both hands pinched at once) must work with no instrument selected too, not only
        # while an instrument is active -- otherwise two-hand pinch fell through to the single-hand
        # air-draw/pointer path instead and was read as a draw or a click. Routing only kicks in
        # once both hands are already pinched (or an in-progress zoom needs to see its release), so
        # ordinary single-hand drawing and pointer-clicking in "hand" mode are unaffected.
        visible = {h["id"]: h for h in hands if h["in_frame"] and h["gesture"] not in {"partial", "stabilizing"}}
        tooth_side = ("right" if session.get("hand_swap") else "left") if session.get("virtual_hand") else None
        def pinched(h):
            return h["gesture"] == "pinch" and h["pinch_ratio"] <= .42 and not (h["id"] == tooth_side and h.get("shape") and wrapped(h))
        self.now = self.clock()
        self._loss_grace = NATURAL_LOSS if tooth_side else LOSS_GRACE
        for side, h in visible.items():
            if side in self._missed and not self._recently_seen(side):
                self._forget(side)  # Back after a real loss: open the palm before grabbing again.
            self._seen_at[side] = self.now
            if gripping(h):
                self._grip_at[side] = self.now
        self._missed = {"left", "right"} - set(visible)
        # Updated every frame (not just while _bimanual runs) so the routing check just below sees
        # the same grace window _bimanual uses for its own zoom detection -- otherwise a pinch that
        # lands a frame early on one hand, while in "hand" mode with no tool selected, would never
        # even reach _bimanual long enough for that grace window to help.
        for side, h in visible.items():
            if pinched(h):
                self._pinch_at[side] = self.now
        both_pinched = all(side in visible and self._pinch_recent(side) for side in ("left", "right"))
        if session["tool"] != "hand" or both_pinched or self.zoom_anchor or session.get("virtual_hand"):
            return self._bimanual(session, hands, context, aspect, session.get("hand_swap", False), session["tool"] != "hand")
        action, feedback = self._single_step(session, hands, preferred, context, aspect)
        return [action] if action else [], feedback

    def _pinch_recent(self, side):
        return self.now - self._pinch_at[side] <= PINCH_GRACE

    def _bimanual(self, session, hands, context, aspect, swapped=False, tool_active=True):
        rotate_side = "right" if swapped else "left"
        natural = session.get("virtual_hand", False)
        edge = next((h for h in hands if h["id"] == rotate_side and leaving(h)), None) if natural else None
        if edge and (rotate_side in self.dual_anchors or rotate_side in self.armed):
            self._seen_at[rotate_side] = self.now  # Still there, so coming back continues the hold.
        grip = None
        if context != self.context:
            self.reset()
            self.context = context
        visible = {h["id"]: h for h in hands if h["in_frame"] and h["gesture"] not in {"partial", "stabilizing"}}
        self.armed = {side for side in self.armed if side in visible or self._recently_seen(side)}
        def solid(h):
            return natural and bool(h.get("shape"))  # Its 3D pose is known.
        def opened(h):
            if solid(h):  # An instrument is often held between thumb and finger with the others out.
                return flat_open(h) and (h["id"] == rotate_side or h["pinch_ratio"] > .6)
            return h["gesture"] in {"open_palm", "neutral"} and h["extended_fingers"] >= 3 and h["pinch_ratio"] > .6
        def pinched(h):
            return h["gesture"] == "pinch" and h["pinch_ratio"] <= .42 and not (solid(h) and h["id"] == rotate_side and wrapped(h))
        self.armed.update(side for side,h in visible.items() if opened(h))
        if natural and not self.release_all:
            # A hand that was holding a moment ago and is still closed goes on, whatever interrupted it:
            # a lost picture, another instrument or another layer.
            self.armed.update(side for side in visible if self.now - self._held_at[side] <= RESUME_WITHIN)
        if self.release_all:
            if any(not opened(h) for h in visible.values()):
                return [], self.feedback("release", "Open both palms after zooming before grabbing again")
            self.release_all = False
        # self._pinch_at is kept current by step() every frame (see there for why): a side
        # counts as still-pinched for a moment after it last registered one, so two hands
        # don't have to land a pinch on the exact same camera frame to START being read as
        # zooming together. Once actually zooming, releasing must stay instant (open either hand
        # and it stops that frame), so the grace only ever smooths the entry, never the exit.
        currently_pinched = {side: bool(visible.get(side) and pinched(visible[side])) for side in ("left", "right")}
        both_in_frame = all(side in visible and side in self.armed for side in ("left", "right"))
        tooth_hand = visible.get(rotate_side)
        if natural and rotate_side in self.dual_anchors and not (
                tooth_hand and (not wrapped(tooth_hand) if solid(tooth_hand) else tooth_hand["extended_fingers"] >= 2)):
            zooming = False  # A curled hand holding the tooth can read as a pinch.
        elif self.zoom_anchor is not None:
            zooming = both_in_frame and all(currently_pinched.values())
        else:
            zooming = (
                both_in_frame
                and all(self._pinch_recent(side) for side in ("left", "right"))
                and any(currently_pinched.values())
            )
        if self.zoom_anchor and not zooming:
            if all(currently_pinched[side] or self._blinking(side, visible.get(side)) for side in ("left", "right")):
                return [], self.feedback("zooming", "Holding zoom · keep both pinches in view", ("left", "right"))
            self.reset(require_all=True)
            self.context=context
            return [], self.feedback("release", "Open both palms after zooming before grabbing again")
        if zooming:
            a,b = visible["left"]["center"],visible["right"]["center"]
            span = math.hypot((a["x"]-b["x"])*aspect,a["y"]-b["y"])
            if span < .10:
                self.reset(require_all=True); self.context=context
                return [], self.feedback("release", "Separate your hands, then open both palms")
            if self.zoom_anchor is None:
                self.zoom_anchor={"span":span,"zoom":session["zoom"]}
                self.dual_anchors.clear()
                return [], self.feedback("zooming","Both pinches grabbed · spread to zoom in, bring together to zoom out",("left","right"))
            value=clamp(self.zoom_anchor["zoom"]*(1+deadzone(span/self.zoom_anchor["span"]-1,.015)),.6,1.8)
            return [("zoom",{"value":value})], self.feedback("zooming","Spread hands to zoom in · bring together to zoom out",("left","right"))
        if not tool_active and not natural:
            # Reached with no instrument selected only via step()'s zoom routing, before both
            # hands are actually pinched together (e.g. the user pinched one hand first, or
            # pinched without opening palms to arm first). There is no tooth/instrument to
            # rotate or move here, so wait quietly for the real double-pinch instead of falling
            # through to the rotate/move_tool loop below, which used to fire by mistake.
            return [], self.feedback("waiting", "Open both palms, then pinch both hands together to zoom", list(self.armed))
        gain=session.get("hand_response",.55)
        actions, active, states = [], [], {}
        for side in ("left", "right"):
            h = visible.get(side)
            holds_tooth = natural and side == rotate_side
            if holds_tooth and h is not None:
                grip = reach(h, side, aspect)
            elif holds_tooth and edge:
                # Fingers are guessed out there, so keep the hold but turn nothing until they return.
                grip = {**reach(edge, side, aspect), "near": False}
                if side in self.dual_anchors:
                    self.dual_anchors[side]["held"] = grip["held"] = True
                    active.append(side)
                    states[side] = "Holding · bring your hand back into the picture"
                    continue
            if not tool_active and side != rotate_side:
                states[side] = "Pointer"
                continue
            # Turning the palm hides fingertips, so a held instrument needs a looser grip to stay held.
            loose = ((side != rotate_side or natural) and side in self.dual_anchors and h is not None
                     and not clearly_open(h) and (h["pinch_ratio"] <= .6 or h["extended_fingers"] <= 1))
            letting_go = False
            if h is not None and solid(h):
                # Half-open keeps the hold; only fingers that stay straight for a moment let go.
                if not opened(h):
                    self._closed_at[side] = self.now
                loose = side in self.dual_anchors and not opened(h)
                letting_go = side in self.dual_anchors and opened(h) and self.now - self._closed_at[side] >= OPEN_FOR
            if side in self.dual_anchors and not loose and not letting_go and (
                    h is not None and solid(h) or
                    self._blinking(side, h, TOOTH_GRACE if holds_tooth else GRIP_GRACE)
                    # One frame of stray fingers is not an opened hand: wait for the settled reading.
                    or holds_tooth and h is not None and clearly_open(h) and h["gesture"] in {"fist", "pinch"}):
                self.dual_anchors[side]["held"] = True
                active.append(side)
                if grip and holds_tooth:
                    grip["held"] = True
                states[side] = "Holding · keep the hand in view"
                continue
            if h is None:
                self.dual_anchors.pop(side, None)
                states[side] = "Show the whole hand"
                continue
            held = loose or (wrapped(h) if holds_tooth else gripping(h) or solid(h) and fingers_along(h)[0] == 4)
            if holds_tooth and held and side not in self.dual_anchors and side in self.armed and not grip["near"]:
                states[side] = "Bring your hand to the tooth"  # It takes hold on arrival.
                continue
            if opened(h):
                self.armed.add(side)
                self._held_at[side] = -math.inf
                if self.dual_anchors.pop(side, None) and natural:
                    actions += self._before_opening(side, solid(h), session)
                states[side] = ("Close your hand to hold the tooth" if grip["near"] else "Bring your hand to the tooth") if holds_tooth else "Ready · grip or pinch"
                continue
            if not held or side not in self.armed:
                if self.dual_anchors.pop(side, None):
                    self.armed.discard(side)
                states[side] = "Open palm to rearm"
                continue
            if side == rotate_side and pinched(h) and not (natural and held):
                self.dual_anchors.pop(side,None)
                states[side]="Pinch with the other hand too to zoom"
                continue
            active.append(side)
            if natural:
                self._held_at[side] = self.now
            if holds_tooth:
                grip["held"] = True
            mode = "rotate" if side == rotate_side else "move_tool"
            states[side] = "Holding the tooth" if holds_tooth else "Tooth · fist to rotate" if side == rotate_side else "Instrument · follows your hand"
            anchor = self.dual_anchors.get(side)
            if anchor and anchor.get("held"):
                anchor = None  # Continue from here without a jump.
            if anchor and anchor["mode"] != mode:
                self.dual_anchors.pop(side)
                self.armed.discard(side)
                active.remove(side)
                states[side] = "Open palm before changing gesture"
                continue
            if anchor is None:
                self._trail[side].clear()
                self.dual_anchors[side] = {"mode": mode, "center": dict(h["center"]), "span": palm_span(h,aspect),
                    "rotation": dict(session["rotation"]), "zoom": session["zoom"],
                    "position": dict(session["tool_position"]), "tool_rotation": dict(session["tool_rotation"]),
                    "turn": palm_turn(h), "last_roll": h["roll"], "roll": 0.0, "depth": 0.0, "followed": palm_turn(h)}
                continue
            if natural or side != rotate_side:
                anchor["followed"] = follow_turn(anchor["followed"], palm_turn(h))
                turned = rotation.multiply(anchor["followed"], rotation.inverse(anchor["turn"]))
            dx = deadzone(h["center"]["x"]-anchor["center"]["x"], .003)
            dy = deadzone(h["center"]["y"]-anchor["center"]["y"], .003)
            # A smaller deadzone plus a stronger multiplier below make push/pull toward and away
            # from the camera register sooner and move the instrument further per inch of travel,
            # since the log(palm-size-ratio) signal this reads from a monocular camera is inherently
            # small and was easy to miss entirely at the old .035/1.8 values.
            depth = anchor["depth"] = follow(anchor["depth"], math.log(palm_span(h,aspect)/anchor["span"]), .02)
            anchor["roll"] += (h["roll"]-anchor["last_roll"]+180)%360-180
            anchor["last_roll"] = h["roll"]
            if holds_tooth:
                angles = rotation.to_specimen(rotation.multiply(turned, rotation.from_specimen(**anchor["rotation"])))
                actions.append(("rotate", {"yaw": clamp(angles["yaw"],-180,180), "pitch": clamp(angles["pitch"],-100,100), "roll": clamp(angles["roll"],-180,180)}))
            elif side == rotate_side:
                r = anchor["rotation"]
                actions.append(("rotate", {"yaw": clamp(r["yaw"]+dx*420*gain,-180,180), "pitch": tilt(r["pitch"]+dy*300*gain,r["pitch"]),
                    "roll": clamp(r["roll"]+deadzone(anchor["roll"],1)*.9*gain,-180,180)}))
            else:
                # The instrument turns exactly as far as the palm did since the grab, about the same
                # axis, so flipping the hand flips it. Moving toward the screen moves it into the scene.
                p = anchor["position"]
                angles = rotation.to_angles(rotation.multiply(turned, rotation.from_angles(**anchor["tool_rotation"])))
                actions.append(("move_tool", {"x": clamp(p["x"]+dx*4.2*gain,-1,1), "y": clamp(p["y"]-dy*4.2*gain,-1,1), "z": clamp(p["z"]-depth*3.4*gain,-1,1),
                    **{k: clamp(v,-180,180) for k,v in angles.items()}}))
            if natural:
                self._trail[side].append((self.now, *actions[-1]))
        tool_side = "left" if rotate_side == "right" else "right"
        usable = self.armed if tool_active else self.armed & {rotate_side}
        phase = "bimanual" if len(active) == 2 else "rotating" if active == [rotate_side] else "moving_tool" if active else "ready" if usable else "release" if visible.keys() & ({rotate_side} if not tool_active else set(visible)) else "waiting"
        label = (f"{rotate_side.capitalize()}: tooth · {tool_side.capitalize()}: instrument · open to release" if active
                 else f"Open palms · {rotate_side} controls tooth, {tool_side} controls instrument")
        if natural and not tool_active:
            label = states[rotate_side] if rotate_side in visible or active else f"Show your {rotate_side} hand to hold the tooth"
        feedback = self.feedback(phase, label, active)
        if grip:
            feedback["grip"] = grip
        feedback["roles"] = states
        return actions, feedback

    def _before_opening(self, side, solid, session):
        """Undo what opening the fingers itself did to the object that was just let go."""
        since = (self._closed_at[side] if solid else self.now) - LET_GO_LOOKBACK
        earlier = [entry for entry in self._trail[side] if entry[0] <= since]
        self._trail[side].clear()
        if not earlier:
            return []
        _, kind, was = earlier[-1]
        convert, key = (rotation.from_specimen, "rotation") if kind == "rotate" else (rotation.from_angles, "tool_rotation")
        turn = rotation.multiply(convert(**session[key]), rotation.inverse(convert(**{k: was[k] for k in ("yaw", "pitch", "roll")})))
        # A larger change was a deliberate turn that ended in letting go.
        return [(kind, was)] if math.hypot(*rotation.to_vector(turn)) < math.radians(25) else []

    def _hold_single(self, visible):
        owners = self.anchor["owners"]
        blinking = [side for side in owners if self._blinking(side, visible.get(side))]
        steady = [side for side in owners if side in visible and gripping(visible[side])]
        if not blinking or len(blinking) + len(steady) != len(owners):
            return False
        self.anchor["held"] = True
        return True

    def _held_feedback(self):
        phase = {"rotate": "rotating", "move_tool": "moving_tool", "zoom": "zooming"}[self.anchor["mode"]]
        return self.feedback(phase, "Holding · keep the hand in view", self.anchor["owners"])

    def _single_step(self, session, hands, preferred, context, aspect=4/3):
        if context != self.context:
            self.reset()
            self.context = context
        visible = {h["id"]: h for h in hands if h["in_frame"] and h["gesture"] not in {"partial", "stabilizing"}}
        self.armed = {side for side in self.armed if side in visible or self._recently_seen(side)}
        if not visible and self.anchor and self._hold_single(visible):
            return None, self._held_feedback()
        if not visible and self.armed and not self.anchor:
            return None, self.feedback("ready", "Ready · grip or pinch to grab")
        if not visible:
            self.reset()
            self.context = context
            message = "No hands detected · show an open palm in the video" if not hands else "Keep the whole hand and fingertips inside the video" if any(not h["in_frame"] for h in hands) else "Hold an open hand briefly to take control"
            return None, self.feedback("waiting", message)
        def pinching(h):
            return h["gesture"] == "pinch" and h["pinch_ratio"] <= 0.42
        def gripping(h):
            return h["gesture"] == "fist" and h["extended_fingers"] <= 1
        def opened(h):
            return h["gesture"] in {"open_palm", "neutral"} and h["extended_fingers"] >= 3 and h["pinch_ratio"] > 0.6
        if self.needs_release:
            if self.release_all and any(gripping(h) or pinching(h) for h in visible.values()):
                return None, self.feedback("release", "Open your hands before taking control")
            self.armed = {side for side,h in visible.items() if opened(h)}
            self.needs_release = not bool(self.armed)
            if self.armed:
                self.release_all = False
            phase = "ready" if self.armed else "release" if any(gripping(h) or pinching(h) for h in visible.values()) else "waiting"
            return None, self.feedback(phase, "Ready · grip or pinch to grab" if self.armed else "Open a hand before taking control")
        self.armed.update(side for side,h in visible.items() if opened(h))
        pinches = [side for side in ("left", "right") if side in self.armed and side in visible and pinching(visible[side])]

        def operation(hand):
            if gripping(hand) or pinching(hand) and session["tool"] == "hand":
                return "rotate"
            if pinching(hand):
                return "move_tool"
            return None

        mode, owners = None, ()
        if len(pinches) == 2:
            mode, owners = "zoom", tuple(pinches)
        elif self.anchor:
            old = self.anchor
            side = old["owners"][0]
            if old["mode"] != "zoom" and side in visible and operation(visible[side]) == old["mode"]:
                mode, owners = old["mode"], old["owners"]
        else:
            for side in (preferred, "left" if preferred == "right" else "right"):
                if side in self.armed and side in visible and operation(visible[side]):
                    mode, owners = operation(visible[side]), (side,)
                    break
        if self.anchor and (mode, owners) != (self.anchor["mode"], self.anchor["owners"]):
            # Two pinches may take over a one-hand grab without moving the scene.
            if mode != "zoom" and self._hold_single(visible):
                return None, self._held_feedback()
            if mode != "zoom":
                self.reset(require_all=self.anchor["mode"] == "zoom")
                self.context = context
                return None, self.feedback("release", "Release the grab, then open your hands")
            self.anchor = None
        if mode is None:
            return None, self.feedback("ready", "Ready · grip or pinch to grab")
        if mode == "zoom":
            a,b = (visible[side]["center"] for side in owners)
            span = math.hypot((a["x"]-b["x"]) * aspect, a["y"]-b["y"])
            if span < 0.10:
                self.reset(require_all=True)
                self.context = context
                return None, self.feedback("release", "Separate your hands, then open them to rearm")
        hand = visible[owners[0]]
        if self.anchor and self.anchor.get("held"):
            self.anchor = None  # Continue from here without a jump.
        if self.anchor is None:
            self.anchor = {"mode": mode, "owners": owners, "center": dict(hand["center"]),
                "rotation": dict(session["rotation"]), "position": dict(session["tool_position"]),
                "zoom": session["zoom"], "span": span if mode == "zoom" else None,
                "last_roll": hand["roll"], "roll": 0.0}
            return None, self.feedback({"rotate":"rotating","move_tool":"moving_tool","zoom":"zooming"}[mode], "Grabbed · move your hands; release to stop", owners)
        anchor = self.anchor
        if mode == "zoom":
            value = clamp(anchor["zoom"] * (1 + deadzone(span / anchor["span"] - 1, 0.015)), 0.6, 1.8)
            return ("zoom", {"value": value}), self.feedback("zooming", "Pinch both hands · spread to zoom in", owners)
        dx = deadzone(hand["center"]["x"] - anchor["center"]["x"], 0.003)
        dy = deadzone(hand["center"]["y"] - anchor["center"]["y"], 0.003)
        if mode == "move_tool":
            payload = {"x": clamp(anchor["position"]["x"] + dx * 3, -1, 1), "y": clamp(anchor["position"]["y"] - dy * 3, -1, 1)}
            return ("move_tool", payload), self.feedback("moving_tool", "Moving instrument · release the pinch to stop", owners)
        anchor["roll"] += (hand["roll"] - anchor["last_roll"] + 180) % 360 - 180
        anchor["last_roll"] = hand["roll"]
        gain=session.get("hand_response",.55)
        payload = {"yaw": clamp(anchor["rotation"]["yaw"] + dx * 420*gain, -180, 180),
            "pitch": tilt(anchor["rotation"]["pitch"] + dy * 300*gain, anchor["rotation"]["pitch"]),
            "roll": clamp(anchor["rotation"]["roll"] + deadzone(anchor["roll"], 1)*.9*gain, -180, 180)}
        return ("rotate", payload), self.feedback("rotating", "Rotating tooth · open your hand to release", owners)
