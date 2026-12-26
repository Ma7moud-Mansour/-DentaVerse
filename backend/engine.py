import base64
import copy
import math
import os
import time
from collections import deque
from pathlib import Path
from uuid import UUID, uuid4

from backend.airdraw import AirDraw, DRAW_NAMES, DRAW_PHASES
from backend.context import GUIDANCE, LAYER_ORDER, LAYERS, content_for, gaze_heatmap
from backend.gestures import GestureLibrary
from backend.protocol import Message, check_fresh
from backend.preview import validate_camera_image
from backend.hands import validate_hands
from backend.hand_control import HandControl
from backend.wave import RightWave, WAVE_PHASES, open_wave_palm
from backend import coursework
from backend.storage import LEVELS, PROFILES, Store, clean_person_name
from backend import faceid
from backend import learning_test
from backend.gaze import GazeCalibration
from backend.expression import EMOTIONS, ExpressionTracker, validate as validate_expression
from backend.warnings_engine import MODES as WARNING_MODES, WarningTracker
from backend.specimens import DEFAULT_SPECIMEN, SPECIMENS, specimen_catalog

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OBJECT_TEMPLATES = ROOT / "data" / "templates" / "object-gestures.json"

# The instrument registry: add or remove a kind here (plus its geometry/bounds in
# frontend/src/instruments.js) rather than touching every call site that used to
# hardcode the tuple. "hand" is always the no-instrument baseline.
TOOL_KINDS = ("hand", "mirror", "explorer", "probe")

POINTER_ZONES = {"off", "ui", "stage"}
PAIRING_STATES = {"pairing", "confirm", "paired", "failed"}
SCREENS = {"studio", "atlas", "setup", "workbench", "review", "journal", "guide", "preferences", "quiz"}

# Context sensing thresholds (seconds / centimetres). Hysteresis keeps the interface calm.
AWAY_AFTER, BACK_AFTER = 15.0, 0.8
AUDIENCE_ON, AUDIENCE_OFF = 1.5, 2.5
FATIGUE_AFTER, FATIGUE_GAP = 60.0, 8.0
NEAR_CM, FAR_CM, ZONE_MARGIN = 55.0, 110.0, 8.0
# Approximate webcam geometry: an adult face is ~15 cm wide; 2*tan(65°/2) ≈ 1.27.
FACE_CM_FACTOR = 15.0 / 1.27


def empty_face() -> dict:
    return {"available": False, "faces": 0, "match": None, "enroll": None, "enrolled": None}


def empty_context() -> dict:
    return {"presence": "unknown", "people": 0, "audience": False, "distance_cm": None, "zone": None, "fatigue": False,
            "active_seconds": 0.0, "sensing": False, "emotion": None}


def new_session() -> dict:
    return {"id": str(uuid4()), "screen": "studio", "selected_tooth": None, "isolated": False,
        "rotation": {"yaw": 0.0, "pitch": 0.0, "roll": 0.0}, "zoom": 1.0, "layer": "surface", "tool": "hand",
        "tool_position": {"x": 0.7, "y": 0.0, "z": 0.0}, "tool_rotation": {"yaw": 0.0, "pitch": 0.0, "roll": 0.0}, "checkpoints": [], "paused": False,
        "pause_reason": None, "mode": "manual", "hand_response": 0.55, "wave_enabled": True, "hand_swap": False, "virtual_hand": True,
        "away_pause_enabled": True, "gesture_epoch": 0, "note": "", "saved": False}


def number(value, lower: float, upper: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lower <= value <= upper:
        raise ValueError(f"Expected a finite number between {lower} and {upper}")
    return float(value)


def phone_gate_default() -> bool:
    """The phone is the key: the workspace opens only for a learner identified over Bluetooth."""
    return os.environ.get("DENTAVERSE_PHONE_GATE", "1") != "0"


class Engine:
    def __init__(self, store: Store, phone_gate: bool | None = None, object_templates: str | Path = DEFAULT_OBJECT_TEMPLATES):
        self.store = store
        self.phone_gate = phone_gate_default() if phone_gate is None else phone_gate
        self._object_library = GestureLibrary(object_templates, origin="live_object")
        self.gaze_calibration = GazeCalibration()
        self.state = {"profile": copy.deepcopy(PROFILES["guest"]), "identity_source": "manual_guest",
            "pending_identity": None, "session": new_session(), "tracking": "offline",
            "workers": {"vision": False, "bluetooth": False},
            "bluetooth": {"status": "offline", "devices": [], "error": None, "pairing": None, "apple_nearby": False,
                "presence": {"enabled": False, "watched": [], "present": []}},
            "context": empty_context(), "face": empty_face(), "gaze": None, "gaze_heatmap": None, "object": None, "welcome": None, "locked": None, "narration": None,
            "gate": {"enabled": self.phone_gate}, "assistant": {"available": False, "stage": "hello"}, "pointer": "off", "voice": {"enabled": True, "available": False},
            "vision": {"calibrated": False, "dominant_hand": "right", "capturing": False, "template_counts": {}, "error": None,
                "calibration_progress": 0.0, "calibration_status": "idle", "capture_name": None, "pending_capture": False, "pose": None,
                "draw_counts": {}},
            "services": {name: {"status": "stopped", "managed": False, "error": None} for name in ("vision", "bluetooth")},
            "warning": {"mode": "distance", "level": "safe", "message": None, "violation": False, "available": False},
            "last_gesture": None, "events": [],
            "capabilities": {"source": "none", "yolo": False, "face_id": False, "expression": False, "gaze": False},
            "object_control": {"capturing": False, "name": None, "points": 0, "counts": self._object_library.counts, "error": None},
            "screen_gaze": self.gaze_calibration.snapshot(time.monotonic()),
            "learning_test": {"questions": learning_test.public_questions(), "pre": None, "post": None},
            "object_rotate": {"phase": "off", "message": "Switch to Object mode to rotate the specimen by turning the tracked prop"}}
        self._object_rotate_last_angle = None
        self.hand_controller = HandControl()
        self._warning_tracker = WarningTracker(self.state["warning"]["mode"])
        self._warning_key = None
        self.state["hand_control"] = HandControl.feedback("off", "Enable hand controls to move the specimen")
        self._hand_dirty = False
        self._last_hand_checkpoint = time.monotonic()
        self._last_pose_event = None
        self._last_wave = -math.inf
        self._absent_since = self._present_since = None
        self._crowd_since = self._alone_since = None
        self._active_since = self._last_active = None
        self._distance = None
        self._signed_out: set[str] = set()  # Devices that must leave once before signing in again.
        self._face_signed_out: str | None = None  # A face-signed-out learner must leave the camera once.
        self._face_absent_since = None
        self._face_streak: tuple[str | None, int] = (None, 0)
        self._gaze_history: deque = deque(maxlen=60)
        self._object_capture: list | None = None
        self._object_capture_track_id = None
        self._object_capture_name: str | None = None
        self._object_capture_started = None
        self._enroll: dict | None = None
        self.expression = ExpressionTracker()
        self._emotion_quiet: dict[str, float] = {}  # emotion -> time until which its suggestion stays dismissed
        self.seen: set[str] = set()
        self.order: deque[str] = deque()
        self._restore_workspace()

    def checkpoint(self):
        self.store.save_workspace(self.state["profile"]["id"], self.state["session"], self.state["vision"]["dominant_hand"], time.time())
        self._hand_dirty = False
        self._last_hand_checkpoint = time.monotonic()

    def _restore_workspace(self, profile_id: str | None = None):
        # On process start (profile_id is None) nobody has signed in yet this run, so there is no
        # "this learner's own workspace" to ask for -- fall back to whoever checkpointed last, same
        # as the old single-slot behavior. Once learners are switching between each other via
        # _switch(), profile_id is always given, and each learner only ever sees their own save.
        cold_start = profile_id is None
        record = self.store.load_workspace(profile_id)
        if not record or record.get("version") != 1:
            return
        try:
            profile_id = record.get("profile_id")
            if not isinstance(profile_id, str) or profile_id not in self.profiles():
                raise ValueError("Invalid saved profile")
            saved = record["session"]
            if not isinstance(saved, dict):
                raise ValueError("Invalid saved session")
            s = new_session()
            s.update({key: saved[key] for key in s if key in saved})
            UUID(s["id"])
            if s["screen"] not in SCREENS:
                raise ValueError("Invalid saved screen")
            if s["selected_tooth"] == 16:  # pre-catalog saved sessions stored the bare FDI number
                s["selected_tooth"] = DEFAULT_SPECIMEN
            if s["selected_tooth"] is not None and s["selected_tooth"] not in SPECIMENS:
                raise ValueError("Invalid saved tooth")
            if any(type(s[key]) is not bool for key in ["isolated", "paused", "saved", "wave_enabled", "hand_swap", "virtual_hand", "away_pause_enabled"]):
                raise ValueError("Invalid saved state flags")
            if s["isolated"] and s["selected_tooth"] not in SPECIMENS:
                raise ValueError("Invalid isolated specimen")
            s["rotation"] = {"yaw": number(s["rotation"]["yaw"], -180, 180), "pitch": number(s["rotation"]["pitch"], -100, 100), "roll": number(s["rotation"].get("roll", 0), -180, 180)}
            s["zoom"] = number(s["zoom"], 0.6, 1.8)
            s["hand_response"] = number(s["hand_response"], .25, 1.25)
            s["tool_position"] = {k: number(s["tool_position"].get(k, 0), -1, 1) for k in ("x", "y", "z")}
            s["tool_rotation"] = {k: number(s["tool_rotation"].get(k, 0), -180, 180) for k in ("yaw", "pitch", "roll")}
            if s["layer"] not in LAYERS or s["tool"] not in TOOL_KINDS or s["mode"] not in {"manual", "gesture", "hand", "object"}:
                raise ValueError("Invalid saved controls")
            if not isinstance(s["checkpoints"], list) or len(s["checkpoints"]) > 3 or any(p not in {"located", "inspected", "mirror_placed"} for p in s["checkpoints"]):
                raise ValueError("Invalid saved checkpoints")
            if not isinstance(s["note"], str) or len(s["note"]) > 4000 or type(s["gesture_epoch"]) is not int or s["gesture_epoch"] < 0:
                raise ValueError("Invalid saved reflection or epoch")
            if s["pause_reason"] not in {None, "manual", "tracking", "away"}:
                raise ValueError("Invalid saved pause state")
            s["gesture_epoch"] += 1
            hand = record.get("hand")
            hand = hand if isinstance(hand, str) and hand in {"left", "right"} else "right"
            self.state["profile"] = copy.deepcopy(self.profiles()[profile_id])
            if cold_start:
                # Nobody has signed in yet this run; reflect that the active learner was picked
                # up from disk, not identified by any sensor. A live switch (_switch() passed an
                # explicit profile_id) keeps whatever identity_source it just set -- bluetooth,
                # face, etc. -- since this is that same learner's own prior work, not a guess.
                self.state["identity_source"] = "restored_session"
            self.state["session"] = s
            self.state["vision"]["dominant_hand"] = hand
            if s["mode"] in {"gesture", "hand"}:
                self._pause("tracking")
        except (KeyError, ValueError, TypeError, AttributeError):
            # A malformed checkpoint must not prevent opening the journal.
            return

    def profiles(self) -> dict:
        """Built-in demo profiles plus learners linked to a Bluetooth device."""
        linked = {u["id"]: {"id": u["id"], "name": u["name"], **coursework.profile(u["level"]), "device_name": u["device_name"],
                            "device": u["device"]} for u in self.store.users()}
        return {**PROFILES, **linked}

    def _linked(self) -> dict:
        """Device address -> learner for every linked device (face-only learners have none)."""
        return {u["device"]: u for u in self.store.users() if u["device"]}

    def snapshot(self) -> dict:
        profiles = self.profiles()
        present = set(self.state["bluetooth"]["presence"]["present"])
        users = [{"id": u["id"], "name": u["name"], "level": u["level"], "device_name": u["device_name"],
                  "device_hint": (u["device"] or "")[-5:], "near": bool(u["device"]) and u["device"] in present,
                  "phone": bool(u["device"]), "face": u["face"]} for u in self.store.users()]
        board = [{**row, "name": profiles.get(row["user_id"], {"name": "Former learner"})["name"]} for row in self.store.leaderboard()]
        state = copy.deepcopy(self.state)
        state["profile"].pop("device", None)
        state["learning_test"]["gain"] = self.store.learning_test_gain(self.state["profile"]["id"]) if self.state["profile"]["id"] != "guest" else None
        return {**state, "course": coursework.view(self.store.db, state), "content": content_for(self.state, store=self.store), "journal": self.store.journal(self.state["profile"]["id"]),
                "users": users, "leaderboard": board, "content_items": self.store.content_items(), "specimens": specimen_catalog()}

    def worker_context(self) -> dict:
        """Extra coordinator context sent to sensor workers with every broadcast."""
        s, presence = self.state["session"], self.state["bluetooth"]["presence"]
        watch = sorted(self._linked()) if presence["enabled"] else []
        return {"presence_watch": watch[:8],
                "air_draw": s["mode"] == "hand" and not s["paused"] and s["screen"] == "workbench" and s["isolated"]
                            and self.state["pointer"] != "ui" and self._object_capture is None and not self.gaze_calibration.active,
                "object_rotate": s["mode"] == "object"}

    def worker_status(self, source: str, connected: bool):
        self.state["workers"][source] = connected
        service = self.state["services"][source]
        service["status"] = "running" if connected else "stopping" if service["managed"] and service["status"] == "stopping" else "starting" if service["managed"] else "stopped"
        if source == "vision" and not connected:
            if self.state["tracking"] != "camera_unavailable":
                self.state["tracking"] = "offline"
            self.state["vision"]["calibrated"] = False
            self.state["vision"]["capturing"] = False
            self.state["vision"]["pending_capture"] = False
            self.state["vision"]["calibration_status"] = "idle"
            self.state["vision"]["calibration_progress"] = 0.0
            self.state["vision"]["pose"] = None
            self.state["context"] = empty_context()
            self._absent_since = self._present_since = self._crowd_since = self._alone_since = None
            self._distance = None
            self.state["face"] = empty_face()
            self.gaze_calibration.reset()
            self._clear_object_capture("Camera stopped; capture cancelled")
            self.state["object"] = self.state["gaze"] = self.state["gaze_heatmap"] = None
            self.state["capabilities"] = {"source": "none", "yolo": False, "face_id": False, "expression": False, "gaze": False}
            self.state["screen_gaze"] = self.gaze_calibration.snapshot(time.monotonic())
            self.expression.reset()
            self._enroll = None
            self._face_streak = (None, 0)
            if self.state["session"]["mode"] in {"gesture", "hand"}:
                self._pause("tracking")
                if self._hand_dirty:
                    self.checkpoint()
        elif source == "bluetooth":
            self.state["bluetooth"]["status"] = "idle" if connected else "offline"
            self.state["bluetooth"]["pairing"] = None
            if connected and self.phone_gate and self.store.users():
                self._watch_presence()

    def _watch_presence(self):
        """Watch every linked phone so the right learner signs in and the workspace locks when they leave."""
        presence = self.state["bluetooth"]["presence"]
        if not presence["enabled"]:
            self.state["bluetooth"]["presence"] = {"enabled": True, "watched": [], "present": []}

    def _pause(self, reason: str):
        if self.state["session"]["paused"] and self.state["session"]["pause_reason"] == reason:
            return
        self._clear_object_capture()
        self.state["session"].update(paused=True, pause_reason=reason)
        self.state["session"]["gesture_epoch"] += 1
        self.state["vision"]["capturing"] = False
        self.state["vision"]["pending_capture"] = False
        self._reset_hand_control("paused", "Scene paused · resume, then open your hand")

    def _reset_hand_control(self, phase="waiting", message="Open your hand to take control"):
        self.hand_controller.reset()
        self.state["hand_control"] = HandControl.feedback(phase, message)

    def _hand_camera_ready(self):
        pose = self.state["vision"]["pose"]
        # Local runtimes can sample the Windows wall clock at different precision.
        # A few milliseconds ahead is not a camera outage; larger clock errors
        # remain invalid, and the stale-frame deadline stays at 0.8 seconds.
        return self.state["workers"]["vision"] and pose and pose["hand_tracking"] and pose["control_epoch"] is not None and -0.05 <= time.time() - pose["timestamp"] <= 0.8

    def _object_camera_ready(self):
        pose = self.state["vision"]["pose"]
        return self.state["workers"]["vision"] and bool(pose) and bool(pose.get("object_sensing")) and -0.05 <= time.time() - pose["timestamp"] <= 0.8

    def _apply_object_rotation(self, obj):
        """Mode 'object': turning the tracked physical prop rotates the specimen the same way a
        hand pinch-rotate does, using the prop's own ArUco-marker heading (see backend/aruco.py)
        rather than its position. Guards mirror _apply_hand_frame's: paused/wrong screen/gaze
        calibration/an in-progress $1 capture all take priority, same reasons as for hands."""
        s = self.state["session"]
        if s["mode"] != "object":
            self.state["object_rotate"] = {"phase": "off", "message": "Switch to Object mode to rotate the specimen by turning the tracked prop"}
            self._object_rotate_last_angle = None
        elif s["paused"]:
            self.state["object_rotate"] = {"phase": "paused", "message": "Scene paused · resume to continue"}
            self._object_rotate_last_angle = None
        elif s["screen"] != "workbench" or not s["isolated"]:
            self.state["object_rotate"] = {"phase": "waiting", "message": "Open a specimen to rotate it with the tracked prop"}
            self._object_rotate_last_angle = None
        elif self.gaze_calibration.active:
            self.state["object_rotate"] = {"phase": "waiting", "message": "Finish gaze calibration before controlling the scene"}
            self._object_rotate_last_angle = None
        elif self._object_capture is not None:
            self.state["object_rotate"] = {"phase": "waiting", "message": "Finish the object gesture before rotating the scene with the prop"}
            self._object_rotate_last_angle = None
        elif obj is None or obj.get("angle") is None:
            self.state["object_rotate"] = {"phase": "waiting", "message": "Show the marked side of the prop to the camera"}
            self._object_rotate_last_angle = None
        else:
            angle = obj["angle"]
            if self._object_rotate_last_angle is not None:
                # Shortest signed angular path, so crossing the 0/360 wrap never causes a 359-degree jump.
                delta = (angle - self._object_rotate_last_angle + 180) % 360 - 180
                s["rotation"]["yaw"] = ((s["rotation"]["yaw"] + delta + 180) % 360) - 180
            self._object_rotate_last_angle = angle
            self.state["object_rotate"] = {"phase": "active", "message": "Turning the prop rotates the specimen"}

    def expire_hand_tracking(self):
        s = self.state["session"]
        if s["mode"] == "hand" and not s["paused"] and not self._hand_camera_ready():
            self._pause("tracking")
            self.checkpoint()
            return True
        return False

    def _apply_hand_frame(self, message):
        s, pose = self.state["session"], self.state["vision"]["pose"]
        previous_phase = self.state["hand_control"]["phase"]
        if s["mode"] != "hand":
            self._reset_hand_control("off", "Enable hand controls to move the specimen")
        elif s["paused"]:
            self._reset_hand_control("paused", "Scene paused · resume, then open your hand")
        elif s["screen"] != "workbench" or not s["isolated"]:
            self._reset_hand_control("waiting", "Open a specimen to use hand controls")
        elif self.gaze_calibration.active:
            self._reset_hand_control("waiting", "Finish gaze calibration before controlling the scene")
        elif self._object_capture is not None:
            self._reset_hand_control("waiting", "Finish the object gesture before moving the scene with your hands")
        elif self.state["vision"]["capturing"] or self.state["vision"]["pending_capture"]:
            self._reset_hand_control("waiting", "Finish the gesture recording before controlling the scene")
        elif self.state["pointer"] == "ui" and not self._tooth_hand_free():
            # The hand pointer is over the interface: a pinch there clicks, it must not grab the specimen.
            self._reset_hand_control("waiting", "Point at the specimen to grab it")
        elif not self._hand_camera_ready() or pose["control_epoch"] != s["gesture_epoch"]:
            self._reset_hand_control("waiting", "Waiting for fresh hand tracking · open your hand")
        else:
            image = pose.get("image")
            aspect = image["width"] / image["height"] if image else 4/3
            hands = pose["hands"]
            if self.state["pointer"] == "ui":  # The pointer hand clicks; the other may still hold the tooth.
                # A closed fist is never a click, so it may take or keep the instrument from anywhere.
                side = self.state["vision"]["dominant_hand"]
                hands = [h for h in hands if h["id"] != side or s["tool"] != "hand" and (
                    h["gesture"] != "pinch" or side in self.hand_controller.dual_anchors)]
            actions, feedback = self.hand_controller.step(s, hands, self.state["vision"]["dominant_hand"], (s["id"], s["gesture_epoch"], s["tool"]), aspect)
            self.state["hand_control"] = feedback
            for kind, payload in actions:
                if kind == "zoom" and s["zoom"] == payload["value"]:
                    continue
                if kind == "rotate" and all(s["rotation"].get(k) == v for k,v in payload.items()):
                    continue
                if kind == "move_tool" and all((s["tool_position"] if k in {"x","y","z"} else s["tool_rotation"]).get(k) == v for k,v in payload.items()):
                    continue
                before = (copy.deepcopy(s["rotation"]), s["zoom"], copy.deepcopy(s["tool_position"]), copy.deepcopy(s["tool_rotation"]))
                self._action(kind, payload)
                if before != (s["rotation"], s["zoom"], s["tool_position"], s["tool_rotation"]):
                    self._hand_dirty = True
        active = {"rotating", "moving_tool", "zooming", "bimanual"}
        self._track_fatigue(self.state["hand_control"]["phase"] in active, time.monotonic())
        if self._hand_dirty and (time.monotonic() - self._last_hand_checkpoint >= 0.5 or previous_phase in active and self.state["hand_control"]["phase"] not in active):
            self.checkpoint()
        self._update_warning(s)

    def _tooth_hand_free(self):
        s = self.state["session"]
        return s["virtual_hand"] and self.state["vision"]["dominant_hand"] != ("right" if s["hand_swap"] else "left")

    def _update_warning(self, s: dict):
        """Feed the live instrument-tip position (backend.warnings_engine) each hand frame.

        Live-wiring this was previously deferred (see PROGRESS.md) -- tools/warning_study.py
        proved the decision logic on synthetic tip paths first; this streams the real
        Three.js tool-tip position (s["tool_position"]) the same way during actual play.
        """
        w = self.state["warning"]
        live = s["mode"] == "hand" and s["screen"] == "workbench" and s["isolated"] and not s["paused"] and s["tool"] != "hand"
        if not live:
            w.update(level="safe", message=None, violation=False, available=False)
            self._warning_key = None
            return
        key = (s["tool"], s["selected_tooth"])
        if key != self._warning_key:
            self._warning_tracker = WarningTracker(w["mode"])
            self._warning_key = key
        tip = (s["tool_position"]["x"], s["tool_position"]["y"], s["tool_position"]["z"])
        result = self._warning_tracker.update(tip, time.monotonic())
        w.update(level=result["level"], message=result["message"], violation=result["violation"], available=True)

    def _set_warning_mode(self, mode: str):
        if mode not in WARNING_MODES:
            raise ValueError(f"Unknown warning mode: {mode!r}")
        self.state["warning"]["mode"] = mode
        self._warning_key = None

    def _track_fatigue(self, active: bool, now: float):
        """Mid-air arm work tires quickly ("gorilla arm"); suggest a rest after sustained use."""
        c = self.state["context"]
        if active:
            if self._active_since is None or self._last_active is None or now - self._last_active > FATIGUE_GAP:
                self._active_since = now
            self._last_active = now
        elif self._last_active is not None and now - self._last_active > FATIGUE_GAP:
            self._active_since = self._last_active = None
        c["active_seconds"] = float(int(now - self._active_since)) if self._active_since is not None else 0.0
        if c["active_seconds"] >= FATIGUE_AFTER and not c["fatigue"]:
            c["fatigue"] = True

    def _sense(self, pose: dict, now: float):
        """Turn camera observations into context: presence, audience and viewing distance."""
        c, s = self.state["context"], self.state["session"]
        faces = pose.get("faces")
        if faces is None:
            return
        c["sensing"] = True
        body = sum(1 for p in pose["landmarks"][11:13] if p["visibility"] >= .5) if pose["landmarks"] else 0
        seen = faces["count"] > 0 or body == 2 or bool(pose["hands"])
        if seen:
            self._absent_since = None
            self._present_since = self._present_since or now
            if c["presence"] != "present" and now - self._present_since >= BACK_AFTER:
                returning = c["presence"] == "away"
                c["presence"] = "present"
                if returning and s["paused"] and s["pause_reason"] == "away":
                    s.update(paused=False, pause_reason=None)
                    s["gesture_epoch"] += 1
                    self._reset_hand_control("waiting", "Welcome back · open your hand to take control")
                    self._welcome("back")
        else:
            self._present_since = None
            self._absent_since = self._absent_since or now
            if c["presence"] != "away" and now - self._absent_since >= AWAY_AFTER:
                c["presence"] = "away"
                if s["mode"] == "hand" and s["screen"] == "workbench" and not s["paused"] and s["away_pause_enabled"]:
                    self._pause("away")
                    self.checkpoint()
        # Audience: two or more faces for a moment switch to a presentation-safe display.
        crowd = faces["count"] >= 2
        if crowd:
            self._alone_since = None
            self._crowd_since = self._crowd_since or now
            if not c["audience"] and now - self._crowd_since >= AUDIENCE_ON:
                c["audience"] = True
        else:
            self._crowd_since = None
            self._alone_since = self._alone_since or now
            if c["audience"] and now - self._alone_since >= AUDIENCE_OFF:
                c["audience"] = False
        c["people"] = faces["count"]
        if pose.get("expression_sensing"):
            # Facial expression: only with exactly one face in view (whose face would it be otherwise?).
            emotion = self.expression.update(pose["expression"] if faces["count"] == 1 else None, now)
            label = emotion["label"] if emotion else None
            c["emotion"] = None if label is None else {"label": label, "dismissed": self._emotion_quiet.get(label, -math.inf) > now}
        # Proxemics: estimate viewing distance from the apparent face width.
        if faces["largest"] > 0:
            estimate = FACE_CM_FACTOR / faces["largest"]
            previous = self._distance if c["distance_cm"] is not None else None
            # Smooth small changes; jump straight to a new reading after a large move (another person).
            smoothed = estimate if previous is None or abs(estimate - previous) > 60 else previous + .25 * (estimate - previous)
            self._distance = max(20.0, min(400.0, smoothed))
            # Publish 5 cm steps so jitter does not repaint the interface.
            c["distance_cm"] = int(5 * round(self._distance / 5))
            zone = c["zone"]
            d = c["distance_cm"]
            if zone is None:
                zone = "near" if d < NEAR_CM else "far" if d > FAR_CM else "medium"
            elif zone == "near" and d > NEAR_CM + ZONE_MARGIN:
                zone = "far" if d > FAR_CM else "medium"
            elif zone == "far" and d < FAR_CM - ZONE_MARGIN:
                zone = "near" if d < NEAR_CM else "medium"
            elif zone == "medium":
                zone = "near" if d < NEAR_CM - ZONE_MARGIN else "far" if d > FAR_CM + ZONE_MARGIN else "medium"
            c["zone"] = zone

    def _checkpoint(self, name: str):
        points = self.state["session"]["checkpoints"]
        if name not in points:
            points.append(name)

    def _welcome(self, kind: str):
        profile = self.state["profile"]
        self.state["welcome"] = {"id": str(uuid4()), "kind": kind, "at": time.time(), "name": profile["name"], "level": profile["level"],
                                 "user_id": profile["id"], "device_name": profile.get("device_name", ""), "source": self.state["identity_source"]}

    def _switch(self, user_id: str, source: str):
        profiles = self.profiles()
        if user_id not in profiles:
            raise ValueError("Unknown application UserID; register a profile before connecting")
        outgoing = self.state["profile"]["id"]
        if outgoing != "guest" and outgoing in profiles:
            # Save the outgoing learner's own in-progress work before handing the workspace to
            # someone else -- otherwise it only ever reflected whoever checkpointed most recently.
            self.checkpoint()
        self.state["profile"] = copy.deepcopy(profiles[user_id])
        self.state["identity_source"] = source
        self.state["pending_identity"] = None
        self.state["locked"] = None
        self.state["session"] = new_session()
        self._restore_workspace(user_id)
        self._gaze_history.clear()
        self.gaze_calibration.reset()
        self.state["screen_gaze"] = self.gaze_calibration.snapshot(time.monotonic())
        self.state["gaze"] = None
        self._clear_object_capture()
        self.state["gaze_heatmap"] = None
        if source in {"bluetooth", "face"}:
            self._welcome("hello")

    def _identify(self, user_id: str, source: str):
        if user_id not in self.profiles() or user_id == "guest":
            raise ValueError("Unknown application UserID")
        if user_id == self.state["profile"]["id"]:
            if source in {"bluetooth", "face"} and self.state["identity_source"] not in {"bluetooth", "face"}:
                self.state["identity_source"] = source
                self._welcome("hello")
            self.state["identity_source"] = source
            return
        session = self.state["session"]
        if session["selected_tooth"] is not None and not session["saved"]:
            self.state["pending_identity"] = {"id": user_id, "source": source}
        else:
            self._switch(user_id, source)

    def apply(self, message: Message) -> dict:
        check_fresh(message)
        if message.source == "vision" and message.type == "POSE_FRAME":
            if message.session_id != self.state["session"]["id"]:
                raise ValueError("Pose frame belongs to another session")
            previous_pose = self.state["vision"]["pose"]
            if previous_pose and (message.timestamp < previous_pose["timestamp"] or message.event_id == self._last_pose_event):
                return {"type": "ack", "event_id": message.event_id, "status": "preview_stale"}
            self.state["vision"]["pose"] = self._pose(message)
            self._last_pose_event = message.event_id
            context_before = copy.deepcopy((
                self.state["context"],
                self.state["session"]["paused"],
                self.state["welcome"],
                bool((self.state["gaze_heatmap"] or {}).get("distracted")),
                self.state["warning"]["level"],
            ))
            self._sense(self.state["vision"]["pose"], time.monotonic())
            self._apply_hand_frame(message)
            pose = self.state["vision"]["pose"]
            attention_before = (self.state["screen_gaze"]["ready"], bool((self.state["screen_gaze"].get("heatmap") or {}).get("distracted")))
            gaze = pose.get("gaze")
            self.state["gaze"] = gaze
            # Hand frames may arrive faster than gaze is sampled; repeats must not skew its history.
            sampled = message.payload.get("gaze_sampled") is not False
            if sampled or gaze is None:
                self.gaze_calibration.update(gaze, time.monotonic())
                self.state["screen_gaze"] = self.gaze_calibration.snapshot(time.monotonic())
            if gaze is not None and not sampled:
                pass
            elif gaze is not None:
                self._gaze_history.append(gaze)
                self.state["gaze_heatmap"] = gaze_heatmap(list(self._gaze_history))
                if self.state["profile"]["id"] != "guest":
                    self.store.log_gaze(self.state["profile"]["id"], gaze["x"], gaze["y"], time.time())
            else:
                self._gaze_history.clear()
                self.state["gaze_heatmap"] = None
            if pose.get("object_sensing"):
                obj = pose.get("object")
                self.state["object"] = obj
                if self._object_capture is not None:
                    if obj is not None and obj["track_id"] == self._object_capture_track_id:
                        self._object_capture.append((obj["cx"], obj["cy"]))
                        self.state["object_control"]["points"] = len(self._object_capture)
                        if len(self._object_capture) > 1000 or time.monotonic()-self._object_capture_started > 12:
                            self._clear_object_capture("Capture exceeded 12 seconds; try a shorter stroke")
                    else:
                        self._clear_object_capture("Object lost or changed; capture cancelled")
            else:
                obj = None
            # Called every frame (not only while object_sensing is true), same as _apply_hand_frame,
            # so a dropped or never-loaded YOLO detector resets object_rotate's own status instead
            # of leaving it stuck on whatever it last showed.
            self._apply_object_rotation(obj)
            attention_after = (self.state["screen_gaze"]["ready"], bool((self.state["screen_gaze"].get("heatmap") or {}).get("distracted")))
            changed = attention_before != attention_after or context_before != (
                self.state["context"],
                self.state["session"]["paused"],
                self.state["welcome"],
                bool((self.state["gaze_heatmap"] or {}).get("distracted")),
                self.state["warning"]["level"],
            )
            return {"type": "ack", "event_id": message.event_id, "status": "context" if changed else "preview"}
        if message.source == "vision" and message.type == "FACE_SEEN":
            before = copy.deepcopy((self.state["face"], self.state["profile"]["id"], self.state["identity_source"],
                                    self.state["welcome"], self.state["pending_identity"]))
            self._face(message.payload, time.monotonic())
            changed = before != (self.state["face"], self.state["profile"]["id"], self.state["identity_source"],
                                 self.state["welcome"], self.state["pending_identity"])
            if changed and before[1] != self.state["profile"]["id"]:
                self.checkpoint()
            return {"type": "ack", "event_id": message.event_id, "status": "applied" if changed else "observed"}
        if message.event_id in self.seen:
            return {"type": "ack", "event_id": message.event_id, "status": "duplicate"}
        session = self.state["session"]
        if message.source == "ui" and message.session_id != session["id"]:
            raise ValueError("Session changed; refresh before sending another action")
        if message.source == "vision" and message.type in {"GESTURE_RECOGNIZED", "GESTURE_REJECTED"} and message.session_id != session["id"]:
            raise ValueError("Gesture belongs to a different session")
        if message.source == "bluetooth" and message.type == "USER_IDENTIFIED" and message.session_id != session["id"]:
            raise ValueError("Identity read belongs to a previous workspace; reconnect the peripheral")
        # Reject failed actions transactionally, including partial nested changes.
        previous = copy.deepcopy(self.state)
        try:
            if message.source == "ui":
                self._action(message.type, message.payload)
                if message.type in {"navigate", "select_tooth", "isolate", "layer", "tool", "toggle_tool", "cycle_tool", "reset", "new_session", "sign_out", "set_mode", "preview_profile", "vision_stop"}:
                    self._clear_object_capture()
                if message.type in {"new_session", "sign_out"}:
                    self.gaze_calibration.reset()
                    self.state["screen_gaze"] = self.gaze_calibration.snapshot(time.monotonic())
            elif message.source == "vision":
                self._vision(message)
            elif message.source == "bluetooth":
                self._bluetooth(message.type, message.payload)
            else:
                raise ValueError("Unsupported event source")
        except (ValueError, KeyError, TypeError):
            self.state = previous
            raise
        self.seen.add(message.event_id)
        self.order.append(message.event_id)
        if len(self.order) > 2048:
            self.seen.remove(self.order.popleft())
        self.state["events"] = ([{"id": message.event_id, "source": message.source, "type": message.type, "timestamp": message.timestamp}] + self.state["events"])[:20]
        if message.source == "ui" or message.type in {"USER_IDENTIFIED", "GESTURE_RECOGNIZED"}:
            interrupts = {"navigate", "select_tooth", "isolate", "rotate", "zoom", "layer", "tool", "toggle_tool", "cycle_tool", "move_tool", "place_tool", "reset", "set_mode", "hand_response", "virtual_hand", "wave_enabled", "pause", "resume", "vision_hand", "vision_calibrate", "vision_start", "vision_stop", "capture_start", "capture_stop", "capture_cancel", "template_record", "new_session", "preview_profile", "confirm_identity", "face_sign_in_now", "ble_sign_in_now"}
            if message.source == "ui" and message.type in interrupts and (self.state["session"]["mode"] == "hand" or previous["session"]["mode"] == "hand"):
                if self.state["session"]["gesture_epoch"] == previous["session"]["gesture_epoch"]:
                    self.state["session"]["gesture_epoch"] += 1
                phase = "paused" if self.state["session"]["paused"] else "waiting" if self.state["session"]["mode"] == "hand" else "off"
                self._reset_hand_control(phase, "Scene paused · resume, then open your hand" if phase == "paused" else "Open your hand to take control")
            self.checkpoint()
        return {"type": "ack", "event_id": message.event_id, "status": "applied"}

    def _action(self, action: str, payload: dict):
        s = self.state["session"]
        manipulation = {"select_tooth", "isolate", "rotate", "zoom", "layer", "tool", "toggle_tool", "cycle_tool", "move_tool", "place_tool"}
        if action in manipulation and s["paused"]:
            raise ValueError("Resume the retained scene before manipulating it")
        if action.startswith("course_"):
            coursework.apply(self.store.db, self.state, action, payload)
        elif action == "navigate":
            screen = payload.get("screen")
            if screen not in SCREENS:
                raise ValueError("Unknown screen")
            s["screen"] = screen
        elif action == "select_tooth":
            tooth = payload.get("tooth")
            if tooth == 16:  # legacy callers (and the original FDI-16-only delivery) used the bare number
                tooth = DEFAULT_SPECIMEN
            if not isinstance(tooth, (str, int)) or tooth not in SPECIMENS:
                raise ValueError(f"Unknown specimen; choose one of {sorted(SPECIMENS)}")
            s["selected_tooth"] = tooth
        elif action == "isolate":
            if s["selected_tooth"] not in SPECIMENS:
                raise ValueError("Select a specimen first")
            s.update(isolated=True, screen="workbench", saved=False)
            self._checkpoint("located")
        elif action in {"rotate", "zoom", "layer", "tool", "toggle_tool", "cycle_tool", "move_tool", "place_tool"}:
            if not s["isolated"]:
                raise ValueError("Isolate the specimen first")
            if action == "rotate":
                s["rotation"] = {"yaw": number(payload.get("yaw"), -180, 180), "pitch": number(payload.get("pitch"), -100, 100), "roll": number(payload.get("roll", s["rotation"]["roll"]), -180, 180)}
                if abs(s["rotation"]["yaw"]) + abs(s["rotation"]["pitch"]) > 5:
                    self._checkpoint("inspected")
            elif action == "zoom":
                s["zoom"] = number(payload.get("value"), 0.6, 1.8)
            elif action == "layer":
                if payload.get("layer") not in LAYERS:
                    raise ValueError("Unknown tissue layer")
                s["layer"] = payload["layer"]
            elif action == "cycle_tool":
                tools=TOOL_KINDS
                s["tool"]=tools[(tools.index(s["tool"])+1)%len(tools)]
            elif action in {"tool", "toggle_tool"}:
                if payload.get("tool") not in TOOL_KINDS:
                    raise ValueError("Unknown tool")
                s["tool"] = "hand" if action == "toggle_tool" and s["tool"] == payload["tool"] else payload["tool"]
            elif action == "move_tool":
                if s["tool"] == "hand":
                    raise ValueError("Choose an instrument first")
                position = {k: number(payload.get(k, s["tool_position"][k]), -1, 1) for k in ("x", "y", "z")}
                rotation = {k: number(payload.get(k, s["tool_rotation"][k]), -180, 180) for k in ("yaw", "pitch", "roll")}
                s.update(tool_position=position, tool_rotation=rotation)
            elif action == "place_tool":
                if s["tool"] != "mirror":
                    raise ValueError("The activity asks you to place the mirror")
                self._checkpoint("mirror_placed")
            s["saved"] = False
        elif action == "hand_response":
            s["hand_response"] = number(payload.get("value"), .25, 1.25)
        elif action == "wave_enabled":
            if type(payload.get("enabled")) is not bool:
                raise ValueError("Choose whether automatic wave control is enabled")
            s["wave_enabled"] = payload["enabled"]
        elif action == "hand_swap":
            if type(payload.get("enabled")) is not bool:
                raise ValueError("Choose whether hand roles are swapped")
            s["hand_swap"] = payload["enabled"]
        elif action == "virtual_hand":
            if type(payload.get("enabled")) is not bool:
                raise ValueError("Choose whether a virtual hand holds the tooth")
            s["virtual_hand"] = payload["enabled"]
        elif action == "away_pause_enabled":
            if type(payload.get("enabled")) is not bool:
                raise ValueError("Choose whether stepping away pauses the session")
            s["away_pause_enabled"] = payload["enabled"]
        elif action == "reset":
            if payload.get("confirm") is not True:
                raise ValueError("Confirm before resetting the view")
            s.update(rotation={"yaw": 0.0, "pitch": 0.0, "roll": 0.0}, zoom=1.0, tool_position={"x": 0.7, "y": 0.0, "z": 0.0}, tool_rotation={"yaw": 0.0, "pitch": 0.0, "roll": 0.0})
        elif action == "pause":
            self._pause("manual")
        elif action == "resume":
            if self.state["locked"]:
                raise ValueError(f"Locked while {self.state['locked']['user']}'s phone is away. Bring it back, or turn off phone presence.")
            if s["mode"] == "hand" and not self._hand_camera_ready():
                raise ValueError("Restore live hand tracking before resuming, or use manual controls")
            if s["mode"] == "gesture" and (self.state["tracking"] != "ready" or not self.state["vision"]["calibrated"] or not self.state["workers"]["vision"]):
                raise ValueError("Restore calibrated tracking before resuming, or choose manual mode")
            s.update(paused=False, pause_reason=None)
            s["gesture_epoch"] += 1
        elif action == "set_mode":
            mode = payload.get("mode")
            if mode not in {"manual", "gesture", "hand", "object"}:
                raise ValueError("Unknown input mode")
            if mode == "hand" and not self._hand_camera_ready():
                raise ValueError("Start the camera and wait for live hand tracking first")
            if mode == "gesture" and (self.state["tracking"] != "ready" or not self.state["vision"]["calibrated"] or not self.state["workers"]["vision"]):
                raise ValueError("Connect the camera worker and complete calibration first")
            if mode == "object" and not self._object_camera_ready():
                raise ValueError("Connect a camera worker whose YOLO object detector is loaded first")
            s["mode"] = mode
            s["gesture_epoch"] += 1
        elif action == "warning_mode":
            self._set_warning_mode(payload.get("mode"))
        elif action in {"edit_note", "save_session"}:
            note = payload.get("note", "")
            if not isinstance(note, str) or len(note) > 4000:
                raise ValueError("Reflection must be text of at most 4000 characters")
            s["note"] = note
            s["saved"] = action == "save_session"
            if action == "save_session":
                self.store.save(s, self.state["profile"]["id"], note)
        elif action == "new_session":
            if s["selected_tooth"] is not None and not s["saved"] and payload.get("discard") is not True:
                raise ValueError("Save the current session or confirm discarding it")
            self.state["session"] = new_session()
        elif action == "preview_profile":
            self._identify(payload.get("user_id"), "manual_preview")
        elif action == "confirm_identity":
            pending = self.state["pending_identity"]
            if not pending or payload.get("discard") is not True:
                raise ValueError("Explicitly confirm switching away from the current session")
            self._switch(pending["id"], pending["source"])
        elif action == "cancel_identity":
            self.state["pending_identity"] = None
        elif action == "bt_link":
            device = next((d for d in self.state["bluetooth"]["devices"] if d["id"] == payload.get("device_id")), None)
            if device is None:
                raise ValueError("Choose a device from the latest Bluetooth discovery")
            if payload.get("level") not in LEVELS:
                raise ValueError("Choose a valid course role")
            user = self.store.link_device(device["id"], device["name"], payload.get("name"), payload["level"])
            device["user"] = {"id": user["id"], "name": user["name"], "level": user["level"]}
            if self.state["profile"]["id"] == user["id"]:
                self.state["profile"] = copy.deepcopy(self.profiles()[user["id"]])
            self._signed_out.discard(device["id"])
            self._identify(user["id"], "bluetooth")
            if self.phone_gate:
                self._watch_presence()
        elif action == "bt_pair":
            if not self.state["workers"]["bluetooth"]:
                raise ValueError("Start the Bluetooth service first")
            device = next((d for d in self.state["bluetooth"]["devices"] if d["id"] == payload.get("device_id")), None)
            if device is None or device["kind"] != "classic":
                raise ValueError("Choose a phone from the latest Bluetooth discovery")
            self.state["bluetooth"]["pairing"] = {"device_id": device["id"], "status": "pairing", "pin": None, "error": None}
        elif action == "sign_out":
            if payload.get("confirm") is not True:
                raise ValueError("Confirm before signing out")
            own = self.state["profile"].get("device")
            if own:
                self._signed_out.add(own)
            if self.state["identity_source"] == "face":
                self._face_signed_out = self.state["profile"]["id"]
            self._face_streak = (None, 0)
            self.state["profile"] = copy.deepcopy(PROFILES["guest"])
            self.state["identity_source"] = "signed_out"
            self.state["pending_identity"] = self.state["locked"] = self.state["welcome"] = None
            self.state["session"] = new_session()
            self.state["assistant"]["stage"] = "hello"
        elif action == "guest_enter":
            # Voice start: open the workspace without a phone or face, never showing a learner's own work.
            if self.state["locked"]:
                raise ValueError(f"Locked while {self.state['locked']['user']}'s phone is away. Bring it back, or sign out first.")
            if self.state["identity_source"] in {"bluetooth", "face"}:
                raise ValueError("Sign out before continuing as a guest")
            if self.state["profile"]["id"] != "guest":
                self.checkpoint()
                self.state["profile"] = copy.deepcopy(PROFILES["guest"])
                self.state["session"] = new_session()
            self.state["pending_identity"] = self.state["welcome"] = None
            self.state["identity_source"] = "voice_guest"
        elif action == "assistant_skip":
            self.state["assistant"]["stage"] = "ready"
        elif action == "bt_choose":
            # Several linked phones are near: the learner picks themselves on the sign-in screen.
            user = next((u for u in self.store.users() if u["id"] == payload.get("user_id")), None)
            if user is None or user["device"] not in set(self.state["bluetooth"]["presence"]["present"]):
                raise ValueError("That learner's phone is not near this laptop")
            if self.state["identity_source"] == "bluetooth":
                raise ValueError("Sign out before signing in as another learner")
            self._signed_out.discard(user["device"])
            if user["id"] == self.state["profile"]["id"]:
                self.state["identity_source"] = "bluetooth"
                self.state["locked"] = None
                self._welcome("hello")
            else:
                self._switch(user["id"], "bluetooth")
        elif action == "face_enroll":
            if not self.state["workers"]["vision"] or not self.state["face"]["available"]:
                raise ValueError("Start the camera with the face identification models first")
            user_id = payload.get("user_id")
            if user_id is not None:
                user = next((u for u in self.store.users() if u["id"] == user_id), None)
                if user is None:
                    raise ValueError("Choose a registered learner")
                new, name, level = None, user["name"], user["level"]
            else:
                if payload.get("level") not in LEVELS:
                    raise ValueError("Choose a valid course role")
                name, level = clean_person_name(payload.get("name")), payload["level"]
                new = {"name": name, "level": level}
            save_photo = payload.get("save_photo") is True  # Explicit opt-in; absent/falsy never saves one.
            self._enroll = {"user_id": user_id, "new": new, "samples": [], "last": -math.inf, "save_photo": save_photo}
            self.state["face"]["enroll"] = {"user_id": user_id, "name": name, "level": level, "samples": 0,
                                            "target": faceid.ENROLL_SAMPLES, "message": "Look at the camera", "save_photo": save_photo}
            self.state["face"]["enrolled"] = None
        elif action == "face_cancel":
            self._enroll = None
            self.state["face"]["enroll"] = None
        elif action == "face_forget":
            self.store.forget_face(payload.get("user_id") if isinstance(payload.get("user_id"), str) else "")
        elif action == "face_sign_in_now":
            # A manual fallback next to "Recognised <name>": normal sign-in only fires after
            # CONFIRMATIONS consecutive matching frames, so a learner who sees their own name but
            # whose camera angle/lighting keeps breaking that streak had no way to just confirm it
            # themselves. Reuses _face_sign_in's own guards (pending switch, already-signed-in-as-
            # someone-else), so this cannot sign in as anyone the live match did not already name.
            match = self.state["face"]["match"]
            if not match or not match.get("user_id"):
                raise ValueError("No recognised face to sign in as")
            self._face_sign_in(match["user_id"])
        elif action == "dismiss_emotion":
            emotion = self.state["context"].get("emotion")
            if not emotion:
                raise ValueError("No expression suggestion is showing")
            self._emotion_quiet[emotion["label"]] = time.monotonic() + 90.0
            emotion["dismissed"] = True
            if payload.get("rest") is True:
                self._pause("manual")
        elif action == "content_create":
            level, layer, title, body = payload.get("level"), payload.get("layer"), payload.get("title"), payload.get("body")
            if level not in GUIDANCE or layer not in LAYERS:
                raise ValueError("Unknown context (level/layer) for this content item")
            if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
                raise ValueError("Title and body are required")
            self.store.create_content(level, layer, title.strip()[:200], body.strip()[:4000], self.state["profile"]["id"])
        elif action == "content_update":
            item_id, title, body = payload.get("id"), payload.get("title"), payload.get("body")
            if not isinstance(item_id, int):
                raise ValueError("Missing content item id")
            if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
                raise ValueError("Title and body are required")
            if self.store.update_content(item_id, title.strip()[:200], body.strip()[:4000], self.state["profile"]["id"]) is None:
                raise ValueError("Content item not found")
        elif action == "content_delete":
            item_id = payload.get("id")
            if not isinstance(item_id, int):
                raise ValueError("Missing content item id")
            self.store.delete_content(item_id, self.state["profile"]["id"])
        elif action == "read_aloud":
            lang = payload.get("lang", "en")
            if lang not in {"en", "ar"}:
                raise ValueError("Unsupported narration language")
            content = content_for(self.state, store=self.store)
            self.state["narration"] = {
                "id": str(uuid4()),
                "lang": lang,
                "text": f"{content['layer_title']}. {content['layer_text']}",
                "text_ar": f"{content['layer_title_ar']}. {content['layer_text_ar']}",
            }
        elif action == "stop_reading":
            self.state["narration"] = None
        elif action == "voice":
            if type(payload.get("enabled")) is not bool:
                raise ValueError("Choose whether voice narration is on")
            self.state["voice"]["enabled"] = payload["enabled"]
            if not payload["enabled"]:
                self.state["narration"] = None
        elif action == "pointer_zone":
            zone = payload.get("zone")
            if zone not in POINTER_ZONES:
                raise ValueError("Unknown pointer zone")
            self.state["pointer"] = zone
        elif action == "bt_unlink":
            user_id = payload.get("user_id")
            if not isinstance(user_id, str):
                raise ValueError("Choose a linked learner")
            if user_id == self.state["profile"]["id"]:
                raise ValueError("Switch to another learner before unlinking this one")
            self.store.unlink(user_id)
            for device in self.state["bluetooth"]["devices"]:
                if device.get("user") and device["user"]["id"] == user_id:
                    device["user"] = None
        elif action == "bt_presence":
            if type(payload.get("enabled")) is not bool:
                raise ValueError("Choose whether presence detection is on")
            if payload["enabled"] and not self.state["workers"]["bluetooth"]:
                raise ValueError("Start the Bluetooth service first")
            if payload["enabled"] and not self.store.users():
                raise ValueError("Link a phone to a learner before turning on presence")
            self.state["bluetooth"]["presence"] = {"enabled": payload["enabled"], "watched": [], "present": []}
            if not payload["enabled"]:
                self.state["locked"] = None
                if s["paused"] and s["pause_reason"] == "away":
                    s.update(paused=False, pause_reason=None)
        elif action == "dismiss_fatigue":
            if type(payload.get("rest")) is not bool:
                raise ValueError("Choose whether to take a rest")
            self.state["context"].update(fatigue=False, active_seconds=0.0)
            self._active_since = self._last_active = None
            if payload["rest"]:
                self._pause("manual")
        elif action == "quiz_submit":
            score, total, seconds = payload.get("score"), payload.get("total"), payload.get("seconds")
            if type(total) is not int or not 1 <= total <= 50 or type(score) is not int or not 0 <= score <= total:
                raise ValueError("Invalid quiz result")
            seconds = number(seconds, 0, 3600)
            if self.state["profile"]["id"] == "guest":
                raise ValueError("Identify a learner to keep quiz results")
            self.store.save_quiz(self.state["profile"]["id"], score, total, seconds, self.state["profile"]["level"])
        elif action == "learning_test_submit":
            # Graded here, server-side, from the fixed question bank -- a client cannot edit its
            # own score before it is recorded. Kept in its own CSV, separate from task-timing data,
            # per the study protocol: speed and learning outcomes are not the same measurement.
            phase = payload.get("phase")
            if phase not in {"pre", "post"}:
                raise ValueError("phase must be 'pre' or 'post'")
            if self.state["profile"]["id"] == "guest":
                raise ValueError("Identify a learner to keep a learning-test result")
            result = learning_test.grade(payload.get("answers"))
            self.store.save_learning_test(self.state["profile"]["id"], phase, result["score"], result["total"])
            self.state["learning_test"][phase] = result
        elif action == "narrate_done":
            self.state["narration"] = None
        elif action in {"draw_record", "draw_cancel"}:
            if not self.state["workers"]["vision"]:
                raise ValueError("Start the camera first")
            if action == "draw_record" and payload.get("name") not in DRAW_NAMES:
                raise ValueError("Choose circle, V or Z to teach")
        elif action in {"vision_start", "vision_stop", "ble_start", "ble_stop"}:
            source = "vision" if action.startswith("vision") else "bluetooth"
            service = self.state["services"][source]
            if action.endswith("start"):
                if self.state["workers"][source] or service["managed"] or service["status"] in {"starting", "running", "stopping"}:
                    raise ValueError("This service is already starting or running")
                if source == "vision":
                    camera = payload.get("camera", 0)
                    if type(camera) is not int or not 0 <= camera <= 4:
                        raise ValueError("Choose a camera index from 0 to 4")
                    self.state["vision"]["error"] = None
                service.update(status="starting", error=None)
            else:
                if service["status"] == "stopping":
                    raise ValueError("This service is already stopping")
                service.update(status="stopping", error=None)
                if source == "vision":
                    self.state["vision"].update(calibrated=False, capturing=False, pending_capture=False, pose=None, calibration_status="idle", calibration_progress=0.0)
                    s["gesture_epoch"] += 1
                    if s["mode"] in {"gesture", "hand"}:
                        s["mode"] = "manual"
        elif action == "vision_hand":
            if payload.get("hand") not in {"left", "right"}:
                raise ValueError("Choose left or right hand")
            self.state["vision"].update(dominant_hand=payload["hand"], calibrated=False, calibration_progress=0.0, calibration_status="idle")
            s["gesture_epoch"] += 1
            if s["mode"] == "gesture":
                self._pause("tracking")
        elif action in {"ble_scan", "ble_connect", "ble_disconnect"}:
            if not self.state["workers"]["bluetooth"]:
                raise ValueError("Start the Bluetooth worker first")
            if action == "ble_connect" and payload.get("device_id") not in {d["id"] for d in self.state["bluetooth"]["devices"]}:
                raise ValueError("Choose a device from the latest project-service scan")
        elif action == "ble_sign_in_now":
            # A manual fallback for an already-linked device shown as "near": discovery only
            # auto-signs in a device once it is no longer in _signed_out (it must leave BLE range
            # once after a deliberate sign-out), which on a machine with no continuous presence
            # scan -- or simply before the phone has left range -- can never clear on its own, and
            # the device list offered no button at all once a device was already linked.
            device_id = payload.get("device_id")
            if not isinstance(device_id, str):
                raise ValueError("Choose a device")
            row = next((d for d in self.state["bluetooth"]["devices"] if d["id"] == device_id), None)
            if row is None or not row.get("user"):
                raise ValueError("That device is not linked to a learner")
            self._signed_out.discard(device_id)
            self._identify(row["user"]["id"], "bluetooth")
        elif action in {"vision_calibrate", "capture_start", "capture_stop", "capture_cancel", "template_record"}:
            if not self.state["workers"]["vision"]:
                raise ValueError("Start the vision worker first")
            if action == "vision_calibrate" and payload.get("hand", "right") not in {"left", "right"}:
                raise ValueError("Choose left or right hand")
            if action == "vision_calibrate":
                self.state["vision"].update(calibrated=False, calibration_progress=0.0, calibration_status="collecting", capturing=False, pending_capture=False)
                s["gesture_epoch"] += 1
                if s["mode"] == "gesture":
                    self._pause("tracking")
            if action in {"capture_start", "template_record"}:
                if self.state["tracking"] != "ready" or not self.state["vision"]["calibrated"]:
                    raise ValueError("Calibrate visible shoulder and wrist before recording")
                if action == "capture_start" and (s["mode"] != "gesture" or s["paused"]):
                    raise ValueError("Enable gesture mode and resume before recording")
            if action == "template_record" and payload.get("name") not in {"V", "circle", "Z"}:
                raise ValueError("Choose V, circle or Z for the template")
            if action in {"capture_start", "template_record"}:
                if self.state["vision"]["capturing"] or self.state["vision"]["pending_capture"]:
                    raise ValueError("Finish or cancel the current recording first")
                self.state["vision"]["pending_capture"] = True
        elif action.startswith("gaze_"):
            if action == "gaze_calibration_start":
                if not self.state["capabilities"].get("gaze"):
                    raise ValueError("Start the desktop camera with the gaze model first")
                self.gaze_calibration.start()
            elif action == "gaze_calibration_collect":
                self.gaze_calibration.collect(time.monotonic())
            elif action in {"gaze_calibration_cancel", "gaze_calibration_reset"}:
                self.gaze_calibration.reset()
            elif action == "gaze_region":
                r = {k: number(payload.get(k), 0, 1) for k in ("left", "top", "right", "bottom")}
                if r["left"] >= r["right"] or r["top"] >= r["bottom"]:
                    raise ValueError("Invalid specimen region")
                self.gaze_calibration.region = r
            else:
                raise ValueError("Unknown gaze action")
            self.state["screen_gaze"] = self.gaze_calibration.snapshot(time.monotonic())
        elif action in {"object_capture_start", "object_capture_stop", "object_capture_cancel", "object_template_record"}:
            if action == "object_capture_cancel":
                self._clear_object_capture()
                return
            if action in {"object_capture_start", "object_template_record"}:
                pose = self.state["vision"]["pose"]
                if self.state["object"] is None or pose is None or time.time()-pose["timestamp"] > 1.5:
                    raise ValueError("No fresh tracked object; show a cup, bottle or book to the desktop camera")
                if action == "object_template_record" and payload.get("name") not in {"V", "circle", "Z"}:
                    raise ValueError("Choose V, circle or Z for the template")
                if action == "object_capture_start" and (s["screen"] != "workbench" or s["selected_tooth"] is None or s["paused"]):
                    raise ValueError("Open a specimen and resume before controlling it with an object")
                if self._object_capture is not None:
                    raise ValueError("Finish or cancel the current recording first")
                self._object_capture = [(self.state["object"]["cx"], self.state["object"]["cy"])]
                self._object_capture_track_id = self.state["object"]["track_id"]
                self._object_capture_name = payload.get("name") if action == "object_template_record" else None
                self._object_capture_started = time.monotonic()
                self.state["object_control"].update(capturing=True, name=self._object_capture_name, points=1, error=None)
            else:
                if self._object_capture is None:
                    raise ValueError("Start a recording before recognizing or saving")
                pose = self.state["vision"]["pose"]
                if pose is None or time.time()-pose["timestamp"] > 1.5:
                    self._clear_object_capture("Camera stream is stale; record again after reconnecting")
                    return
                path, name = self._object_capture, self._object_capture_name
                self._clear_object_capture()
                try:
                    if name:
                        self._object_library.add(name, path)
                        self.state["object_control"]["counts"] = self._object_library.counts
                        self.state["last_gesture"] = {"name": name, "score": 1.0, "reason": None, "source": "object", "method": "$1", "effect": "Template saved"}
                    else:
                        match = self._object_library.recognize(path)
                        if match["accepted"]:
                            if s["screen"] != "workbench" or s["paused"] or self.state["locked"]:
                                raise ValueError("Open and resume your specimen before applying this gesture")
                            effect = self._shape_command(match["name"])
                            match["effect"] = effect
                        self.state["last_gesture"] = {**match, "source": "object", "method": "$1"}
                except ValueError as exc:
                    self.state["object_control"]["error"] = str(exc)[:200]
                    self.state["last_gesture"] = {"name": None, "score": 0.0, "reason": str(exc)[:200], "source": "object", "method": "$1"}
        else:
            raise ValueError("Unknown action")

    def _clear_object_capture(self, error=None):
        self._object_capture = self._object_capture_track_id = self._object_capture_name = None
        self._object_capture_started = None
        self.state["object_control"].update(capturing=False, name=None, points=0, error=error)

    def _shape_command(self, name):
        s = self.state["session"]
        if name == "circle":
            self._action("layer", {"layer": LAYER_ORDER[(LAYER_ORDER.index(s["layer"])+1) % len(LAYER_ORDER)]})
            return "Next tissue layer"
        if name == "V":
            if not s["isolated"]:
                self._action("isolate", {})
                return "Specimen isolated"
            if s["tool"] == "mirror":
                self._action("place_tool", {})
                return "Mirror placement confirmed"
            self._action("read_aloud", {})
            return "Reading this layer aloud"
        self._pause("manual")
        return "Session paused"

    def _vision(self, message: Message):
        p, kind, s = message.payload, message.type, self.state["session"]
        if kind == "TRACKING_STATUS":
            status = p.get("status")
            if status not in {"ready", "lost", "offline", "camera_unavailable"}:
                raise ValueError("Unknown tracking state")
            self.state["tracking"] = status
            self.state["vision"]["error"] = str(p.get("error", ""))[:300] or None
            if status != "ready" and s["mode"] == "gesture":
                self._pause("tracking")
        elif kind == "VISION_STATUS":
            if "calibrated" in p:
                if not isinstance(p["calibrated"], bool):
                    raise ValueError("Invalid calibration state")
                self.state["vision"]["calibrated"] = p["calibrated"]
            if p.get("dominant_hand") in {"left", "right"}:
                self.state["vision"]["dominant_hand"] = p["dominant_hand"]
            self.state["vision"]["capturing"] = bool(p.get("capturing", False))
            self.state["vision"]["pending_capture"] = False
            self.state["vision"]["capture_name"] = p.get("capture_name") if p.get("capture_name") in {"V", "circle", "Z"} else None
            if "calibration_progress" in p:
                self.state["vision"]["calibration_progress"] = number(p["calibration_progress"], 0, 1)
            if p.get("calibration_status") in {"idle", "collecting", "ready", "needs_position"}:
                self.state["vision"]["calibration_status"] = p["calibration_status"]
            if "error" in p:
                self.state["vision"]["error"] = str(p.get("error") or "")[:300] or None
            if isinstance(p.get("capabilities"), dict):
                self.state["capabilities"] = {k: (str(p["capabilities"].get(k, "desktop"))[:20] if k == "source" else p["capabilities"].get(k) is True) for k in ("source", "yolo", "face_id", "expression", "gaze")}
                if not self.state["capabilities"]["yolo"]:
                    self.state["object"] = None
                    if self._object_capture is not None:
                        self._clear_object_capture("Object tracker unavailable; restart the desktop camera")
            if "face_id" in p:
                self.state["face"]["available"] = p["face_id"] is True
            if isinstance(p.get("template_counts"), dict):
                counts = p["template_counts"]
                if any(key not in {"V", "circle", "Z"} or type(value) is not int or not 0 <= value <= 300 for key, value in counts.items()):
                    raise ValueError("Invalid template counts")
                self.state["vision"]["template_counts"] = counts
            if isinstance(p.get("draw_counts"), dict):
                counts = p["draw_counts"]
                if any(key not in DRAW_NAMES or type(value) is not int or not 0 <= value <= 300 for key, value in counts.items()):
                    raise ValueError("Invalid taught-shape counts")
                self.state["vision"]["draw_counts"] = counts
        elif kind == "GESTURE_REJECTED":
            self.state["last_gesture"] = {"name": "Rejected", "score": p.get("score", 0), "reason": str(p.get("reason", "No reliable match"))[:200]}
        elif kind == "GESTURE_RECOGNIZED":
            if p.get("epoch") != s["gesture_epoch"]:
                raise ValueError("Gesture capture predates the current control state")
            if p.get("kind") == "air_draw":
                self._air_draw(p)
                return
            if p.get("name") == "wave":
                if self._object_capture is not None or self.gaze_calibration.active:
                    raise ValueError("Finish the active capture or calibration before wave commands")
                if s["mode"] != "hand" or s["paused"] or s["screen"] != "workbench" or not s["isolated"] or not s["wave_enabled"] or not self._hand_camera_ready() or self.state["vision"]["capturing"] or self.state["vision"]["pending_capture"]:
                    raise ValueError("Automatic wave control is not currently active")
                score=number(p.get("score"),0,1)
                if p.get("method") != "DollarPy" or p.get("template_origin") != "authored_reference" or score<RightWave.THRESHOLD:
                    raise ValueError("Wave needs an accepted DollarPy classification")
                right=next((h for h in self.state["vision"]["pose"]["hands"] if h["id"] == "right"),None)
                if not open_wave_palm(right):
                    raise ValueError("Show an open right palm for wave control")
                if time.monotonic()-self._last_wave<1.8:
                    raise ValueError("Finish the current wave before switching again")
                self._action("cycle_tool",{})
                s["gesture_epoch"]+=1
                self._reset_hand_control("waiting","Tool changed by wave · open palms before grabbing")
                self._last_wave=time.monotonic()
                self.state["last_gesture"]={"name":"wave","score":score,"reason":None}
                return
            if s["mode"] != "gesture" or s["paused"] or self.state["tracking"] != "ready" or not self.state["vision"]["calibrated"]:
                raise ValueError("Gesture control is not currently active")
            name = p.get("name")
            score = number(p.get("score"), 0, 1)
            if name not in {"V", "circle", "Z"}:
                raise ValueError("Unknown gesture")
            effect = self._shape_command(name)
            self.state["last_gesture"] = {"name": name, "score": score, "reason": None, "method": "$1", "effect": effect}

        else:
            raise ValueError("Unsupported vision event")

    def _air_draw(self, p: dict):
        """Apply a shape drawn in the air with the index finger and recognised by DollarPy."""
        s = self.state["session"]
        if self._object_capture is not None or self.gaze_calibration.active or s["mode"] != "hand" or s["paused"] or s["screen"] != "workbench" or not s["isolated"] or not self._hand_camera_ready():
            raise ValueError("Air drawing works in Live hand controls on an open specimen")
        name, score = p.get("name"), number(p.get("score"), 0, 1)
        if name not in DRAW_NAMES or p.get("method") != "DollarPy" or p.get("template_origin") not in {"authored_reference", "user_taught"}:
            raise ValueError("Air drawing needs an accepted DollarPy classification")
        if score < AirDraw.THRESHOLD:
            raise ValueError("Drawn shape is below the recognition threshold")
        if name == "circle":
            following = LAYER_ORDER[(LAYER_ORDER.index(s["layer"]) + 1) % len(LAYER_ORDER)]
            self._action("layer", {"layer": following})
            effect = f"Layer → {LAYERS[following][0]}"
        elif name == "V":
            if s["tool"] == "mirror":
                self._action("place_tool", {})
                effect = "Mirror placement confirmed"
            else:
                content = content_for(self.state, store=self.store)
                self.state["narration"] = {
                    "id": str(uuid4()),
                    "lang": "en",
                    "text": f"{content['layer_title']}. {content['layer_text']}",
                    "text_ar": f"{content['layer_title_ar']}. {content['layer_text_ar']}",
                }
                effect = "Reading this layer aloud"
        else:
            self._pause("manual")
            self.state["last_gesture"] = {"name": name, "score": score, "reason": None, "effect": "Session paused", "kind": "air_draw"}
            return
        s["gesture_epoch"] += 1
        self._reset_hand_control("waiting", f"{effect} · open your hand to continue")
        self.state["last_gesture"] = {"name": name, "score": score, "reason": None, "effect": effect, "kind": "air_draw"}

    def _face(self, p: dict, now: float):
        """Face identification: enrol a learner's face, or sign in the learner whose face is in view."""
        count, embedding = p.get("count"), p.get("embedding")
        if type(count) is not int or not 0 <= count <= 10:
            raise ValueError("Invalid face count")
        embedding = None if embedding is None else faceid.validate_embedding(embedding)
        if embedding is not None and count != 1:
            raise ValueError("A face embedding needs exactly one face in view")
        f = self.state["face"]
        f["available"], f["faces"] = True, count
        if count == 0:
            self._face_absent_since = self._face_absent_since or now
            if now - self._face_absent_since >= faceid.LEAVE_AFTER:
                self._face_signed_out = None
        else:
            self._face_absent_since = None
        if self._enroll is not None:
            self._enroll_sample(embedding, count, now)
            return
        if embedding is None:
            self._face_streak = (None, 0)
            f["match"] = None
            return
        user_id, score = faceid.best_match(embedding, self.store.faces())
        if user_id is None:
            self._face_streak = (None, 0)
            f["match"] = {"user_id": None, "name": None, "score": round(score, 2)}
            return
        streak = self._face_streak[1] + 1 if self._face_streak[0] == user_id else 1
        self._face_streak = (user_id, streak)
        name = self.profiles().get(user_id, {}).get("name", "Learner")
        f["match"] = {"user_id": user_id, "name": name, "score": round(score, 2)}
        if streak >= faceid.CONFIRMATIONS:
            self._face_sign_in(user_id)

    def _enroll_sample(self, embedding, count: int, now: float):
        enroll, view = self._enroll, self.state["face"]["enroll"]
        if enroll.get("blocked"):
            return
        if embedding is None:
            view["message"] = "Only you should be in view" if count > 1 else "Look at the camera"
            return
        if now - enroll["last"] < faceid.ENROLL_SPACING:
            return
        samples = enroll["samples"]
        if samples and faceid.cosine(embedding, faceid.mean_embedding(samples)) < faceid.ENROLL_CONSISTENCY:
            samples.clear()
            view["message"] = "A different face appeared · starting again"
        else:
            view["message"] = "Hold still · turn your head slightly"
        samples.append(embedding)
        enroll["last"] = now
        view["samples"] = len(samples)
        if len(samples) < faceid.ENROLL_SAMPLES:
            return
        # Refuse to enrol a face that already signs in as someone else.
        mean = faceid.mean_embedding(samples)
        owner, _ = faceid.best_match(mean, self.store.faces())
        if owner is not None and owner != enroll["user_id"]:
            samples.clear()
            enroll["blocked"] = True
            owner_name = self.profiles().get(owner, {}).get("name", "another learner")
            view.update(samples=0, blocked=True,
                        message=f"This face is already enrolled as {owner_name}. Delete that stored face first or have a different person look at the camera.")
            return
        user_id = enroll["user_id"]
        if enroll["new"] is not None:
            user_id = self.store.create_learner(enroll["new"]["name"], enroll["new"]["level"])["id"]
        self.store.save_face(user_id, mean, len(samples))
        if enroll.get("save_photo"):
            self._save_enrollment_photo(user_id)
        self._enroll = None
        self.state["face"]["enroll"] = None
        self.state["face"]["enrolled"] = {"user_id": user_id, "name": view["name"], "has_photo": self.store.has_enrollment_photo(user_id)}
        self._face_signed_out = None
        self._face_streak = (user_id, faceid.CONFIRMATIONS)
        self._face_sign_in(user_id)

    def _save_enrollment_photo(self, user_id: str):
        """Best-effort: a missing or stale frame (desktop worker; no browser preview open) just
        means no photo gets saved -- face sign-in itself never depends on one existing.
        pose["timestamp"] is wall-clock (set from the message), unlike the monotonic clock _face()
        uses for its own timing, so freshness here is checked against time.time()."""
        pose = self.state["vision"]["pose"]
        image = pose.get("image") if pose else None
        if not image or time.time() - pose["timestamp"] > 2.0:
            return
        self.store.save_enrollment_photo(user_id, base64.b64decode(image["data"]))

    def _face_sign_in(self, user_id: str):
        source = self.state["identity_source"]
        if user_id == self._face_signed_out or self.state["pending_identity"] or source == "voice_guest":
            return
        if source in {"bluetooth", "face"} and user_id != self.state["profile"]["id"]:
            # Someone is signed in: another face never takes over their workspace. They sign out first.
            return
        self._identify(user_id, "face" if source != "bluetooth" else "bluetooth")

    def _pose(self, message):
        p = message.payload
        points, trail = p.get("landmarks"), p.get("trail", [])
        if not isinstance(points, list) or len(points) not in {0, 33} or not isinstance(trail, list) or len(trail) > 200:
            raise ValueError("Invalid pose preview dimensions")
        landmarks = [{"x": number(point["x"], -2, 3), "y": number(point["y"], -2, 3), "visibility": number(point["visibility"], 0, 1)} for point in points]
        path = []
        for point in trail:
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError("Invalid preview trajectory")
            path.append([number(point[0], -2, 3), number(point[1], -2, 3)])
        count = p.get("capture_points", 0)
        if type(count) is not int or not 0 <= count <= 1000:
            raise ValueError("Invalid capture sample count")
        epoch = p.get("control_epoch")
        if epoch is not None and (type(epoch) is not int or epoch < 0):
            raise ValueError("Invalid hand control epoch")
        wave = p.get("wave")
        if wave is not None:
            if not isinstance(wave, dict) or wave.get("phase") not in WAVE_PHASES or type(wave.get("turns")) is not int or not 0 <= wave["turns"] <= 2:
                raise ValueError("Invalid wave feedback")
            wave = {"phase": wave["phase"], "turns": wave["turns"]}
        draw = p.get("draw")
        if draw is not None:
            if not isinstance(draw, dict) or draw.get("phase") not in DRAW_PHASES or not isinstance(draw.get("trail", []), list) or len(draw.get("trail", [])) > 120:
                raise ValueError("Invalid air-drawing feedback")
            trail = []
            for point in draw.get("trail", []):
                if not isinstance(point, list) or len(point) != 2:
                    raise ValueError("Invalid air-drawing trail")
                trail.append([number(point[0], -2, 3), number(point[1], -2, 3)])
            result = draw.get("result")
            if result is not None and (not isinstance(result, str) or len(result) > 20):
                raise ValueError("Invalid air-drawing result")
            score = draw.get("score")
            draw = {"phase": draw["phase"], "trail": trail, "result": result,
                    "score": None if score is None else number(score, 0, 1),
                    "recording": draw.get("recording") if draw.get("recording") in DRAW_NAMES else None}
        faces = p.get("faces")
        if faces is not None:
            if not isinstance(faces, dict) or type(faces.get("count")) is not int or not 0 <= faces["count"] <= 10:
                raise ValueError("Invalid face summary")
            faces = {"count": faces["count"], "largest": number(faces.get("largest", 0), 0, 1)}
        expression = p.get("expression")
        if expression is not None:
            expression = validate_expression(expression)
        gaze = p.get("gaze")
        if gaze is not None:
            if not isinstance(gaze, dict):
                raise ValueError("Invalid gaze summary")
            gaze = {"x": number(gaze.get("x"), -1.5, 1.5), "y": number(gaze.get("y"), -1.5, 1.5)}
        obj = p.get("object")
        if obj is not None:
            if not isinstance(obj, dict) or not isinstance(obj.get("label"), str) or type(obj.get("track_id")) is not int:
                raise ValueError("Invalid detected-object summary")
            obj = {"label": obj["label"][:40], "confidence": number(obj.get("confidence"), 0, 1),
                "cx": number(obj.get("cx"), 0, 1), "cy": number(obj.get("cy"), 0, 1),
                "w": number(obj.get("w"), 0, 1), "h": number(obj.get("h"), 0, 1), "track_id": obj["track_id"],
                # Heading from an ArUco marker on the prop (backend/aruco.py); None when no marker
                # is visible this frame -- YOLO's axis-aligned box alone carries no rotation.
                "angle": None if obj.get("angle") is None else number(obj["angle"], 0, 360)}
        return {"wave": wave, "draw": draw, "faces": faces, "expression": expression, "expression_sensing": "expression" in p,
            "gaze": gaze, "object": obj, "object_sensing": "object" in p, "landmarks": landmarks, "trail": path, "capture_points": count,
            "capture_elapsed": number(p.get("capture_elapsed", 0), 0, 9), "timestamp": message.timestamp,
            "image": validate_camera_image(p.get("image")), "hands": validate_hands(p.get("hands", [])),
            "hand_tracking": p.get("hand_tracking") is True, "control_epoch": epoch}

    def _presence(self, present: set, watched: set):
        """Lock when the signed-in learner's phone leaves; sign in or unlock when a linked phone is near."""
        s, profile = self.state["session"], self.state["profile"]
        linked = self._linked()
        # A signed-out phone may sign in again only after it has left once.
        self._signed_out.intersection_update(present)
        own = profile.get("device")
        if self.state["identity_source"] == "bluetooth" and own:
            if own not in watched:
                return
            if own not in present:
                if not self.state["locked"]:
                    self.state["locked"] = {"user": profile["name"], "device_name": profile.get("device_name", "")}
                    if not s["paused"]:
                        self._pause("away")
                        self.checkpoint()
            elif self.state["locked"]:
                self.state["locked"] = None
                if s["paused"] and s["pause_reason"] == "away" and (s["mode"] != "hand" or self._hand_camera_ready()):
                    s.update(paused=False, pause_reason=None)
                    s["gesture_epoch"] += 1
                self._welcome("back")
            return
        if self.state["identity_source"] == "voice_guest":
            return  # Someone is working as a guest: a phone nearby must not replace their scene.
        # Nobody is signed in by phone (guest, restored or demo workspace): a linked phone near signs in.
        nearby = sorted(linked[a]["id"] for a in present if a in linked and a not in self._signed_out)
        if own in present and own not in self._signed_out:
            choice = profile["id"]  # The restored workspace belongs to this phone: keep its work.
        elif len(nearby) == 1:
            choice = nearby[0]
        else:
            return  # Several linked phones near: the learner chooses on screen.
        if choice == profile["id"]:
            self.state["identity_source"] = "bluetooth"
            self.state["locked"] = None
            self._welcome("hello")
        else:
            self._switch(choice, "bluetooth")

    def _bluetooth(self, kind: str, p: dict):
        if kind == "BLE_STATUS":
            if p.get("status") not in {"idle", "scanning", "connecting", "connected", "disconnected", "error"}:
                raise ValueError("Unknown Bluetooth state")
            self.state["bluetooth"]["status"] = p["status"]
            self.state["bluetooth"]["error"] = str(p.get("error", ""))[:300] or None
        elif kind == "BLE_DEVICES":
            devices = p.get("devices")
            if not isinstance(devices, list) or len(devices) > 50:
                raise ValueError("Invalid device list")
            if any(not isinstance(d, dict) or not isinstance(d.get("id"), str) or not isinstance(d.get("name"), str) or len(d["id"]) > 100 or len(d["name"]) > 100 for d in devices):
                raise ValueError("Invalid device information")
            linked = self._linked()
            rows = []
            for d in devices:
                rssi = d.get("rssi")
                if rssi is not None and (type(rssi) is not int or not -127 <= rssi <= 20):
                    raise ValueError("Invalid signal strength")
                user = linked.get(d["id"])
                rows.append({"id": d["id"], "name": d["name"], "kind": d.get("kind") if d.get("kind") in {"classic", "ble"} else "ble",
                             "paired": d.get("paired") is True, "gatt": d.get("gatt") is True, "rssi": rssi,
                             "category": d.get("category") if d.get("category") in {"phone", "computer", "audio", "wearable", "other"} else "other",
                             "user": {"id": user["id"], "name": user["name"], "level": user["level"]} if user else None})
            self.state["bluetooth"]["devices"] = rows
            # An iPhone advertising nearby but not yet discoverable: the screen tells the learner what to open.
            self.state["bluetooth"]["apple_nearby"] = p.get("apple_nearby") is True
            # Discovery doubles as sign-in: one linked phone answering with a live signal identifies its learner.
            # (Windows also lists every phone ever paired, near or not, without a signal.)
            found = {row["user"]["id"] for row in rows if row["user"] and row["rssi"] is not None and row["id"] not in self._signed_out}
            if len(found) == 1:
                self._identify(found.pop(), "bluetooth")
        elif kind == "BLE_PAIRING":
            pairing, device_id = self.state["bluetooth"]["pairing"], p.get("device_id")
            if p.get("status") not in PAIRING_STATES or not isinstance(device_id, str):
                raise ValueError("Invalid pairing report")
            if not pairing or pairing["device_id"] != device_id:
                raise ValueError("Pairing report for a device that was not requested")
            pin = p.get("pin")
            if pin is not None and (not isinstance(pin, str) or not pin.isdigit() or not 4 <= len(pin) <= 8):
                raise ValueError("Invalid pairing code")
            pairing.update(status=p["status"], pin=pin if pin is not None else pairing["pin"], error=str(p.get("error") or "")[:300] or None)
            if p["status"] == "paired":
                for device in self.state["bluetooth"]["devices"]:
                    if device["id"] == device_id:
                        device["paired"] = True
        elif kind == "BT_PRESENCE":
            watched, present = p.get("watched"), p.get("present")
            if not isinstance(watched, list) or not isinstance(present, list) or len(watched) > 8 or not set(present) <= set(watched):
                raise ValueError("Invalid presence report")
            presence = self.state["bluetooth"]["presence"]
            if not presence["enabled"]:
                return
            presence.update(watched=list(watched), present=list(present))
            self._presence(set(present), set(watched))
        elif kind == "USER_IDENTIFIED":
            user_id = p.get("user_id")
            if not isinstance(user_id, str):
                raise ValueError("Invalid application UserID")
            self._identify(user_id, "bluetooth")
        else:
            raise ValueError("Unsupported Bluetooth event")
