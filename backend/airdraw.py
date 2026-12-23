"""Index-finger air drawing: a pointing pose segments the stroke, DollarPy classifies it.

Point with the right index finger (middle, ring and little fingers folded) to put the
"pen" down, draw a shape, then relax the hand to lift the pen. The completed stroke is
matched with the DollarPy ($P) point-cloud recognizer against authored reference shapes
plus any shapes the user teaches. Negative references (lines, zigzags, carets) let the
recognizer refuse a stroke instead of forcing it into the closest command.
"""
import math

from dollarpy import Point, Recognizer, Template

from backend.wave import reference

DRAW_NAMES = ("circle", "V", "Z")
DRAW_PHASES = {"off", "idle", "drawing", "matched", "rejected", "recording", "saved", "cooldown"}


def pointing(hand) -> bool:
    if not hand or not hand.get("in_frame"):
        return False
    f = hand["fingers"]
    return bool(f["index"] and not f["middle"] and not f["ring"] and not f["pinky"] and hand["pinch_ratio"] > 0.45)


def _ellipse(rx, ry, start=0.0, sweep=math.tau, n=40):
    return [Point(.5 + rx * math.cos(start + sweep * i / n), .5 + ry * math.sin(start + sweep * i / n), 1) for i in range(n + 1)]


class CachedRecognizer(Recognizer):
    """DollarPy's $P recogniser with each template normalised once instead of on every call.

    Matching still uses DollarPy's own resampling, scaling, translation and greedy cloud
    match; only the repeated template normalisation is cached so a stroke classifies fast.
    """

    def __init__(self, shapes, n):
        super().__init__([])
        self.n = n
        self.prepared = []
        for name, points in shapes:
            cloud = self._normalize(Template(name, [Point(x, y, 1) for x, y in points]), n)
            if len(cloud) == n:  # DollarPy can drop the final sample on rounding; skip such templates.
                self.prepared.append((name, cloud))

    def class_scores(self, points) -> dict:
        cloud = self._normalize([Point(x, y, 1) for x, y in points], self.n)
        if len(cloud) != self.n:
            cloud = self._normalize([Point(x, y, 1) for x, y in points] + [Point(*points[-1], 1)], self.n)
        if len(cloud) != self.n:
            return {}
        best = {}
        for name, template in self.prepared:
            distance = self._greedy_cloud_match(cloud, template, self.n)
            best[name] = min(best.get(name, math.inf), distance)
        return {name: max((2 - d) / 2, 0.0) for name, d in best.items()}


def _box(w, h):
    return .5 - w / 2, .5 - h / 2, .5 + w / 2, .5 + h / 2


def authored_references():
    """Authored geometric references. $P keeps aspect ratio, so each shape gets several proportions."""
    shapes = []
    for rx, ry in ((.4, .4), (.45, .33), (.33, .45), (.45, .25), (.25, .45), (.45, .18)):
        shapes.append(("circle", _ellipse(rx, ry)))
    for sweep in (.85, .93, 1.08):
        shapes.append(("circle", _ellipse(.4, .36, start=-math.pi / 2, sweep=math.tau * sweep)))
    for w, h in ((.6, .6), (.4, .6), (.8, .5), (.9, .35), (.6, .8)):
        x0, y0, x1, y1 = _box(w, h)
        for tip in (.5, .42, .58):
            shapes.append(("V", reference([(x0, y0), (tip, y1), (x1, y0)])))
        shapes.append(("V", reference([(x0, y0 + h * .15), (.5, y1), (x1, y0)])))
        shapes.append(("V", reference([(x0, y0), (.5, y1), (x1, y0 + h * .15)])))
    for w, h in ((.6, .6), (.8, .5), (.5, .8), (.8, .35)):
        x0, y0, x1, y1 = _box(w, h)
        for slant in (0, .06, -.06):
            shapes.append(("Z", reference([(x0, y0), (x1, y0 + slant), (x0, y1 - slant), (x1, y1)])))
    # Negative references: plausible accidental strokes that must not trigger a command.
    shapes += [
        ("line", reference([(.1, .5), (.9, .5)])),
        ("line", reference([(.5, .1), (.5, .9)])),
        ("line", reference([(.15, .15), (.85, .85)])),
        ("line", reference([(.15, .85), (.85, .15)])),
        ("line", reference([(.1, .55), (.5, .45), (.9, .55)])),
        ("zigzag", reference([(.1, .5), (.3, .4), (.5, .5), (.7, .4), (.9, .5)])),
        ("zigzag", reference([(.2, .5), (.8, .5), (.2, .5), (.8, .5)])),
        ("caret", reference([(.2, .8), (.5, .2), (.8, .8)])),
        ("hook", reference([(.25, .2), (.25, .8), (.75, .8)])),
        ("hook", reference([(.25, .2), (.75, .2), (.75, .8)])),
        ("s_curve", [Point(.5 + .2 * math.sin(i * math.tau / 40), .1 + .8 * i / 40, 1) for i in range(41)]),
    ]
    return shapes


class AirDraw:
    # DollarPy score = max((2 - cloud distance) / 2, 0). Accept a command only when it is the
    # best class, clears an absolute floor and beats every other class by a clear margin.
    THRESHOLD = 0.4
    MARGIN = 0.05
    SAMPLES = 24
    COOLDOWN = 0.8
    DOWN_DELAY = 0.12
    # A circular sweep turns the hand edge-on to the camera partway through, which briefly
    # confuses the per-frame finger-extension read (the detector loses the middle/ring fingers'
    # curl for a few frames). A short UP_DELAY read that flicker as "pen lifted" and ended the
    # stroke early with only the arc drawn so far; this gives real noise room to self-correct
    # before the stroke is cut off.
    UP_DELAY = 0.35
    MAX_STROKE = 10.0

    def __init__(self, threshold: float | None = None):
        self.threshold = self.THRESHOLD if threshold is None else threshold
        self.references = authored_references()
        self.learned: list[tuple[str, list[tuple[float, float]]]] = []
        self._rebuild()
        self.context = None
        self.record_name = None
        self.last_fire = -math.inf
        self.shown_at = -math.inf
        self.feedback = {"phase": "idle", "trail": [], "result": None, "score": None, "recording": None}
        self._reset_stroke()

    def _reset_stroke(self):
        self.points: list[tuple[float, float]] = []
        self.trail: list[list[float]] = []
        self.down = False
        self.point_since = None
        self.release_since = None
        self.started = None
        self.last_seen = None
        self.span = 0.12

    def learn(self, records):
        """Use the user's own taught shapes alongside the authored references."""
        self.learned = [(r["name"], [tuple(p) for p in r["points"]]) for r in records if r.get("name") in DRAW_NAMES]
        self._rebuild()

    def _rebuild(self):
        shapes = [(name, [(p.x, p.y) for p in shape]) for name, shape in self.references] + self.learned
        self.recognizer = CachedRecognizer(shapes, self.SAMPLES)

    def arm_record(self, name):
        if name not in DRAW_NAMES:
            raise ValueError("Choose circle, V or Z to teach")
        self.record_name = name
        self._reset_stroke()
        self._status("recording")

    def cancel_record(self):
        self.record_name = None
        self._reset_stroke()
        self._status("idle")

    def _status(self, phase, result=None, score=None, now=None):
        if phase in {"matched", "rejected", "saved"} and now is not None:
            self.shown_at = now
        self.feedback = {"phase": phase, "trail": [[round(x, 4), round(y, 4)] for x, y in self.trail[-120:]],
                         "result": result, "score": None if score is None else round(score, 4), "recording": self.record_name}

    def class_scores(self, points) -> dict:
        """Best DollarPy score per class."""
        return self.recognizer.class_scores(points)

    def classify(self, points):
        """Return (best_class, score, margin over the runner-up class)."""
        scores = sorted(self.class_scores(points).items(), key=lambda item: item[1], reverse=True)
        if not scores:
            return None, 0.0, 0.0
        (name, best), runner_up = scores[0], scores[1][1] if len(scores) > 1 else 0.0
        return name, best, best - runner_up

    def update(self, hands, now, context, enabled=True, aspect=4 / 3):
        """Feed one camera frame. Returns a finished event dict or None."""
        if context != self.context:
            self.context = context
            self._reset_stroke()
            self._status("recording" if self.record_name else "idle")
        if not enabled:
            self._reset_stroke()
            self._status("off")
            return None
        hand = next((h for h in hands if h["id"] == "right"), None)
        if hand is None:
            if self.down and self.last_seen is not None and now - self.last_seen <= 0.3:
                return None
            return self._finish(now) if self.down else self._idle(now)
        self.last_seen = now
        is_pointing = pointing(hand)
        if not self.down:
            if now - self.last_fire < self.COOLDOWN:
                self.point_since = None
                return self._idle(now)
            if not is_pointing:
                self.point_since = None
                return self._idle(now)
            if self.point_since is None:
                self.point_since = now
            if now - self.point_since < self.DOWN_DELAY:
                return None
            self.down, self.started, self.release_since = True, now, None
            self.span = max(.05, min(.3, hand.get("palm_span", .12)))
        if is_pointing:
            self.release_since = None
            tip = hand["landmarks"][8]
            x, y = tip["x"], tip["y"]
            if not (math.isfinite(x) and math.isfinite(y)):
                return None
            point = (x * aspect, y)
            if not self.points or math.dist(point, self.points[-1]) > 1e-4:
                self.points.append(point)
                self.trail.append([x, y])
            if now - self.started > self.MAX_STROKE:
                self._reset_stroke()
                self.last_fire = now
                self._status("rejected", "too_long", now=now)
                return {"accepted": False, "reason": f"Draw one shape within {self.MAX_STROKE:g} seconds, then relax your hand."}
            self._status("recording" if self.record_name else "drawing")
            return None
        if self.release_since is None:
            self.release_since = now
        if now - self.release_since < self.UP_DELAY:
            return None
        return self._finish(now)

    def _idle(self, now):
        """Keep a result visible briefly, then settle to idle (or keep waiting for a taught shape)."""
        if self.feedback["phase"] in {"matched", "rejected", "saved"} and now - self.shown_at < 1.5:
            return None
        self.trail = []
        self._status("recording" if self.record_name else "idle")
        return None

    def _finish(self, now):
        points, trail = self.points, self.trail
        self._reset_stroke()
        self.trail = trail
        if len(points) < 6:
            self.trail = []
            self._status("recording" if self.record_name else "idle")
            return None
        xs, ys = zip(*points)
        size = max(max(xs) - min(xs), max(ys) - min(ys))
        length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        if size < max(.06, self.span * .9) or length < max(.12, self.span * 1.8):
            # A short point is not a drawing attempt; stay quiet instead of reporting failure.
            self.trail = []
            self._status("recording" if self.record_name else "idle")
            return None
        self.last_fire = now
        if self.record_name:
            name, self.record_name = self.record_name, None
            self._status("saved", name, now=now)
            return {"record": name, "points": [[round(x, 5), round(y, 5)] for x, y in points]}
        name, score, margin = self.classify(points)
        if name not in DRAW_NAMES:
            self._status("rejected", name, score, now)
            label = (name or "scribble").replace("_", " ")
            return {"accepted": False, "name": None, "score": score, "reason": f"That looked like a {label}, not a command shape"}
        if score < self.threshold or margin < self.MARGIN:
            self._status("rejected", name, score, now)
            return {"accepted": False, "name": name, "score": score,
                    "reason": f"Closest shape was {name} ({score:.2f}) but not clearly enough; draw it once more, a little slower"}
        self._status("matched", name, score, now)
        return {"accepted": True, "name": name, "score": score, "margin": round(margin, 4), "method": "DollarPy", "kind": "air_draw",
                "template_origin": "user_taught" if any(n == name for n, _ in self.learned) else "authored_reference"}
