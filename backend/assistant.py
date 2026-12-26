"""Voice assistant: the learner's microphone, Gemini Live and DentaVerse's own actions.

The browser sends 16 kHz PCM only while somebody is speaking. This process holds the API key and
the connection to Google. Gemini can only choose from TOOLS below; every choice then goes through
Hub.dispatch and the same validation as a click. Audio and transcripts are never written to disk
or to the log.
"""
import asyncio
import base64
import json
import logging
import os
import re
import time
from pathlib import Path

from dotenv import dotenv_values
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from backend.context import content_for
from backend.protocol import Message
from backend.specimens import SPECIMENS

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
log = logging.getLogger("dentaverse.voice")

ENDPOINT = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
# Models Google listed with a free tier for live audio on 2026-12-26. Nothing else is accepted, so
# a typo in the settings cannot select a paid-only model.
FREE_MODELS = ("gemini-4-live", "gemini-live-1", "gemini-3.8-live")
IDLE_CLOSE = 75.0  # Google drops a silent connection at 120 s; speech reopens it.
MAX_WAITING_AUDIO = 16000 * 2 * 10  # Ten seconds of speech while the connection opens.
MAX_AUDIO_FRAME = 32768

VOICE = "Iapetus"  # One of Google's prebuilt voices, chosen by the project owner.
INSTRUCTIONS = """You are the voice of DentaVerse, a dental anatomy workbench for adult students who
control a 3D tooth with their hands in front of a camera. Speak the language the learner speaks. If it
is Arabic, use simple Egyptian Arabic and keep the English names of instruments. Use one or two short
sentences: the learner is working while you talk.

Starting: until begin_session has succeeded, the learner has not started. When they greet DentaVerse
("Hello DentaVerse", in any accent, or the same greeting in Arabic), call begin_session. For any other
speech before that, only ask them to say "Hello DentaVerse".

Messages starting with [DentaVerse status] come from the program, not the learner. Tell the learner
what they need from the message, in their language, without reading it out word by word. If the language
is not known yet, use English.

Commands: call the matching function at once, then confirm in a few words. "Give me the mirror" is
set_tool mirror. "Take it away" is set_tool hand. "Show me the nerve" is show_layer pulp. Never say
something was done unless the function result says ok. If it returns an error, explain it simply.
Ignore talk that is clearly between other people.

Teaching: for any fact about teeth or tissues, call get_lesson and use only what it returns. If the
answer is not there, say DentaVerse does not cover it and suggest asking their instructor. Never give
medical advice or discuss a real patient. Do not answer quiz questions. Do not ask for names or any
personal information."""


def _tool(name, description, properties=None, required=()):
    declaration = {"name": name, "description": description}
    if properties:
        declaration["parameters"] = {"type": "OBJECT", "properties": properties, "required": list(required)}
    return declaration


def _choice(description, *values):
    return {"type": "STRING", "description": description, "enum": list(values)}


TOOLS = [
    _tool("begin_session", "Start after the learner greets DentaVerse. Turns on the hand-tracking camera."),
    _tool("start_camera", "Turn the hand-tracking camera on again, or try another attached camera.",
          {"camera": {"type": "INTEGER", "description": "0 is the default camera; 1 to 4 are others."}}),
    _tool("finish_setup", "Continue without waiting for both hands, when the learner asks to skip or can only use one hand."),
    _tool("open_tooth", "Open one tooth in the 3D workbench.",
          {"number": {"type": "INTEGER", "description": "FDI tooth number, for example 16 or 36."}}, ["number"]),
    _tool("set_tool", "Give the learner an instrument. hand means no instrument.",
          {"tool": _choice("Instrument", "hand", "mirror", "explorer", "probe")}, ["tool"]),
    _tool("show_layer", "Show one layer of the tooth. The nerve is the pulp.",
          {"layer": _choice("Layer", "surface", "enamel", "dentin", "pulp")}, ["layer"]),
    _tool("zoom", "Change how large the tooth looks.", {"direction": _choice("Direction", "in", "out", "reset")}, ["direction"]),
    _tool("rotate", "Turn the tooth a little.", {"direction": _choice("Direction", "left", "right", "up", "down")}, ["direction"]),
    _tool("reset_view", "Put the tooth and the instrument back where they started."),
    _tool("open_screen", "Open another screen.",
          {"screen": _choice("Screen", "studio", "atlas", "workbench", "quiz", "journal", "guide")}, ["screen"]),
    _tool("pause", "Pause the session."),
    _tool("resume", "Continue a paused session."),
    _tool("get_lesson", "Get DentaVerse's own teaching text for the tooth and layer on screen."),
    _tool("stop_listening", "Turn the microphone off when the learner asks you to stop listening."),
]
BEFORE_GREETING = {"begin_session", "stop_listening"}
GREETING = re.compile(r"(hello|hallo|hullo|\bhi\b|\bhey\b|هالو|هلو|هاي|[أاإ]هلا).{0,20}(dent|دنت|دينت|دانت)", re.I | re.S)


def settings() -> dict:
    """Read on every use, so saving the key in .env needs no restart."""
    values = {**dotenv_values(ENV_FILE, encoding="utf-8-sig"), **os.environ} if ENV_FILE.is_file() else dict(os.environ)
    model = (values.get("DENTAVERSE_VOICE_MODEL") or FREE_MODELS[0]).strip()
    return {"key": (values.get("GEMINI_API_KEY") or "").strip(), "model": model,
            "enabled": (values.get("DENTAVERSE_VOICE") or "1").strip() != "0"}


def available() -> bool:
    current = settings()
    return bool(current["enabled"] and current["key"] and current["model"] in FREE_MODELS)


def setup_message(model: str, handle: str | None = None) -> dict:
    return {"setup": {
        "model": f"models/{model}",
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}}},
        "systemInstruction": {"parts": [{"text": INSTRUCTIONS}]},
        "tools": [{"functionDeclarations": TOOLS}],
        "inputAudioTranscription": {}, "outputAudioTranscription": {},
        "contextWindowCompression": {"slidingWindow": {}},
        "sessionResumption": {"handle": handle} if handle else {},
    }}


def failure(exc: Exception) -> str:
    """A cause the interface can explain. The exception text itself is never shown or logged."""
    text = str(exc).lower()
    if "api key" in text or "permission denied" in text or "unauthenticated" in text:
        return "key"
    if "quota" in text or "resource_exhausted" in text or "rate limit" in text or "429" in text:
        return "quota"
    return "offline"


class VoiceAssistant:
    """One browser's voice session. The Gemini connection opens on speech and closes when idle."""

    def __init__(self, hub, send_json, send_bytes, endpoint: str = ENDPOINT):
        self.hub, self.send_json, self.send_bytes, self.endpoint = hub, send_json, send_bytes, endpoint
        self.link = None
        self.link_task = None
        self.handle = None
        self.waiting = bytearray()
        self.speech_ended = False
        self.notes: list[str] = []
        self.heard = ""
        self.last_activity = time.monotonic()
        self.retry_at, self.failures = 0.0, 0
        self.stage_since = time.monotonic()
        self.both_since = None
        self.reminded_at, self.reminders = time.monotonic(), 0
        self.camera_was_on = False
        self.last_stage = self.stage

    # ------------------------------------------------------------------ state helpers
    @property
    def state(self):
        return self.hub.engine.state

    @property
    def stage(self):
        return self.state["assistant"]["stage"]

    async def set_stage(self, stage: str):
        self.state["assistant"]["stage"] = stage
        self.stage_since = self.reminded_at = time.monotonic()
        self.both_since, self.reminders = None, 0
        await self.hub.broadcast()

    async def act(self, action: str, **payload):
        await self.hub.dispatch(Message(source="ui", type=action, payload=payload, session_id=self.state["session"]["id"]))

    def hands(self) -> int:
        pose = self.state["vision"]["pose"]
        return len(pose.get("hands") or []) if pose else 0

    def summary(self) -> dict:
        s = self.state["session"]
        tooth = SPECIMENS.get(s["selected_tooth"])
        return {"screen": s["screen"], "tooth": tooth["label"] if tooth and s["isolated"] else None, "tool": s["tool"],
                "layer": s["layer"], "zoom": round(s["zoom"], 2), "paused": s["paused"],
                "hand_control": s["mode"] == "hand", "setup": self.stage}

    # ------------------------------------------------------------------ browser side
    async def audio(self, data: bytes):
        if not data or len(data) > MAX_AUDIO_FRAME or len(data) % 2:
            raise ValueError("Invalid audio frame")
        self.last_activity = time.monotonic()
        if self.link is not None and not self.waiting:
            await self._send_audio(data)
            return
        if time.monotonic() < self.retry_at:
            return
        self.speech_ended = False
        self.waiting.extend(data)
        del self.waiting[:-MAX_WAITING_AUDIO]
        self._open()

    async def speech_end(self):
        if self.link is not None and not self.waiting:
            await self._send({"realtimeInput": {"audioStreamEnd": True}})
        else:
            self.speech_ended = True

    async def note(self, text: str):
        """Tell Gemini what the program observed, so it can guide the learner aloud."""
        self.last_activity = time.monotonic()
        self.notes.append(f"[DentaVerse status] {text}")
        del self.notes[:-3]
        if self.link is not None:
            await self._flush()
        elif time.monotonic() >= self.retry_at:
            self._open()

    # ------------------------------------------------------------------ Gemini side
    def _open(self):
        if self.link_task is None or self.link_task.done():
            self.link_task = asyncio.create_task(self._run_link())

    async def _send(self, message: dict):
        link = self.link
        if link is None:
            return
        try:
            await link.send(json.dumps(message))
        except ConnectionClosed:
            pass  # _run_link reports the reason.

    async def _send_audio(self, data: bytes):
        await self._send({"realtimeInput": {"audio": {"data": base64.b64encode(data).decode(), "mimeType": "audio/pcm;rate=16000"}}})

    async def _flush(self):
        while self.notes:
            await self._send({"realtimeInput": {"text": self.notes.pop(0)}})
        while self.waiting:
            chunk = bytes(self.waiting[:MAX_AUDIO_FRAME])
            del self.waiting[:MAX_AUDIO_FRAME]
            await self._send_audio(chunk)
        if self.speech_ended:
            self.speech_ended = False
            await self._send({"realtimeInput": {"audioStreamEnd": True}})

    async def _run_link(self):
        current = settings()
        await self.send_json({"type": "link", "status": "connecting"})
        status, resumed = "idle", bool(self.handle)
        try:
            async with connect(self.endpoint, additional_headers={"x-goog-api-key": current["key"]}, open_timeout=10,
                               max_size=8 * 1024 * 1024) as link:
                await link.send(json.dumps(setup_message(current["model"], self.handle)))
                async for raw in link:
                    message = json.loads(raw)
                    if "setupComplete" in message:
                        self.link, self.failures = link, 0
                        self.last_activity = time.monotonic()
                        await self.send_json({"type": "link", "status": "live"})
                        await self._flush()
                    else:
                        await self._receive(message)
                    if "goAway" in message:
                        break  # The next words reopen the conversation where it stopped.
                if self.link is None:
                    status = "offline"
        except (OSError, WebSocketException, asyncio.TimeoutError, ValueError) as exc:
            status = failure(exc)
            log.warning("Voice connection ended: %s (%s)", type(exc).__name__, status)
        finally:
            was_live, self.link = self.link is not None, None
        if status != "idle":
            self.waiting.clear()
            self.notes.clear()
            self.speech_ended = False
            if resumed and not was_live:
                self.handle = None  # An expired conversation must not block a new one.
            self.failures += 1
            self.retry_at = time.monotonic() + min(60, 3 * 2 ** self.failures)
        await self.send_json({"type": "link", "status": status})

    async def _receive(self, message: dict):
        update = message.get("sessionResumptionUpdate") or {}
        if update.get("resumable") and update.get("newHandle"):
            self.handle = update["newHandle"]
        content = message.get("serverContent") or {}
        if content.get("interrupted"):
            await self.send_json({"type": "interrupted"})
        for part in (content.get("modelTurn") or {}).get("parts") or []:
            data = (part.get("inlineData") or {}).get("data")
            if data:
                self.last_activity = time.monotonic()
                await self.send_bytes(base64.b64decode(data))
        heard = (content.get("inputTranscription") or {}).get("text")
        if heard:
            self.heard = (self.heard + heard)[-200:]
            await self.send_json({"type": "caption", "who": "learner", "text": heard})
            # The greeting must work even when the model answers it without calling the function.
            if self.stage == "hello" and GREETING.search(self.heard):
                await self.call("begin_session", {})
        said = (content.get("outputTranscription") or {}).get("text")
        if said:
            await self.send_json({"type": "caption", "who": "assistant", "text": said})
        if content.get("turnComplete"):
            self.heard = ""
            await self.send_json({"type": "turn_end"})
        calls = (message.get("toolCall") or {}).get("functionCalls") or []
        if calls:
            responses = [{"id": c.get("id"), "name": c.get("name"), "response": await self.call(c.get("name"), c.get("args") or {})} for c in calls]
            await self._send({"toolResponse": {"functionResponses": responses}})

    # ------------------------------------------------------------------ functions Gemini may call
    async def call(self, name: str, args: dict) -> dict:
        handler = getattr(self, f"_do_{name}", None) if name in {t["name"] for t in TOOLS} else None
        try:
            if handler is None:
                raise ValueError("DentaVerse has no such function")
            if self.state["locked"]:
                raise ValueError("The workspace is locked until the signed-in learner's phone is back")
            if self.stage == "hello" and name not in BEFORE_GREETING:
                raise ValueError('The learner must say "Hello DentaVerse" first')
            result = await handler(**args)
        except (ValueError, TypeError, KeyError) as exc:
            return {"ok": False, "error": str(exc)[:200], "state": self.summary()}
        return {"ok": True, **(result or {}), "state": self.summary()}

    async def begin(self):
        if self.stage == "hello":
            await self.set_stage("camera")
            await self._camera(0)

    async def _camera(self, camera: int):
        service = self.state["services"]["vision"]
        if self.state["workers"]["vision"] or service["status"] in {"starting", "running"}:
            return
        await self.act("vision_start", camera=camera)

    async def _do_begin_session(self):
        await self.begin()
        return {"next": "The camera is starting. A status message will say when to show both hands."}

    async def _do_start_camera(self, camera=0):
        await self._camera(int(camera))
        if self.stage == "camera_error":
            await self.set_stage("camera")

    async def _do_finish_setup(self):
        if self.stage != "ready":
            await self._enter()
        return {"next": "Ask which tooth to open, for example 16 or 36."}

    async def _do_open_tooth(self, number):
        number = int(number)
        specimen = next((key for key in SPECIMENS if key.endswith(f"_{number}")), None)
        if specimen is None:
            raise ValueError("There is no tooth with that FDI number")
        if self.stage != "ready":
            await self._enter()
        await self._take_hands()
        if self.state["session"]["paused"]:
            await self.act("resume")
        await self.act("select_tooth", tooth=specimen)
        await self.act("isolate")

    async def _take_hands(self):
        if self.state["session"]["mode"] != "hand" and self.hub.engine._hand_camera_ready():
            await self.act("set_mode", mode="hand")

    async def _do_set_tool(self, tool):
        await self.act("tool", tool=tool)

    async def _do_show_layer(self, layer):
        await self.act("layer", layer=layer)

    async def _do_zoom(self, direction):
        step = {"in": .25, "out": -.25, "reset": None}[direction]
        now = self.state["session"]["zoom"]
        await self.act("zoom", value=1.0 if step is None else min(1.8, max(.6, now + step)))

    async def _do_rotate(self, direction):
        yaw, pitch = {"left": (-30, 0), "right": (30, 0), "up": (0, -20), "down": (0, 20)}[direction]
        now = self.state["session"]["rotation"]
        await self.act("rotate", yaw=(now["yaw"] + yaw + 180) % 360 - 180, pitch=min(max(80, now["pitch"]), max(min(-80, now["pitch"]), now["pitch"] + pitch)), roll=now["roll"])

    async def _do_reset_view(self):
        await self.act("reset", confirm=True)

    async def _do_open_screen(self, screen):
        if screen == "workbench" and not self.state["session"]["isolated"]:
            raise ValueError("Choose a tooth first")
        await self.act("navigate", screen=screen)

    async def _do_pause(self):
        await self.act("pause")

    async def _do_resume(self):
        await self._take_hands()
        await self.act("resume")

    async def _do_get_lesson(self):
        s = self.state["session"]
        if not s["isolated"]:
            raise ValueError("Open a tooth first")
        content, tooth = content_for(self.state, store=self.hub.engine.store), SPECIMENS[s["selected_tooth"]]
        return {"tooth": tooth["label"], "layer": content["layer_title"], "text": content["layer_text"],
                "text_ar": content["layer_text_ar"], "model_note": tooth["note"],
                "caution": "Educational illustration. Anatomy review by a dentist is pending."}

    async def _do_stop_listening(self):
        await self.send_json({"type": "stop_listening"})

    # ------------------------------------------------------------------ guided start
    async def _enter(self):
        """Open the workspace: a learner already signed in keeps it, anyone else is a guest."""
        if self.state["identity_source"] not in {"bluetooth", "face"}:
            await self.act("guest_enter")
        await self.set_stage("ready")

    async def tick(self):
        now, workers, service = time.monotonic(), self.state["workers"], self.state["services"]["vision"]
        if self.link is not None and now - self.last_activity > IDLE_CLOSE:
            await self.link.close()
        if self.stage == "hello" and self.last_stage != "hello":
            self.handle, self.heard, self.camera_was_on = None, "", False
            if self.link_task is not None:
                self.link_task.cancel()  # Signed out: the next learner starts a new conversation.
        self.last_stage = self.stage
        if self.stage == "camera":
            if workers["vision"] and self.state["vision"]["pose"]:
                self.camera_was_on = True
                await self.set_stage("hands")
                await self.note("The camera is on. Ask the learner to sit back a little and raise both open hands so the camera sees them.")
            elif service["status"] == "error" or now - self.stage_since > 45:
                await self.set_stage("camera_error")
                await self.note("The camera did not start. Ask the learner to check that no other program uses it, then to say: try the camera again.")
        elif self.stage == "hands":
            if not workers["vision"]:
                await self.set_stage("camera_error")
                await self.note("The camera stopped. The learner can say: try the camera again.")
                return
            count = self.hands()
            if count == 2:
                self.both_since = self.both_since or now
                if now - self.both_since >= .8:
                    await self._enter()
                    await self.note("Both hands are tracked and setup is finished. Say so, then ask which tooth to open, for example 16 or 36.")
                return
            self.both_since = None
            if now - self.reminded_at > 12 and self.reminders < 3:
                self.reminded_at, self.reminders = now, self.reminders + 1
                await self.note("Only one hand is visible. Ask the learner to raise the other one too, or to say skip." if count else
                                "No hands are visible yet. Ask the learner to move back a little, face the camera and raise both open hands.")
        elif self.stage == "ready":
            if self.camera_was_on and not workers["vision"]:
                self.camera_was_on = False
                await self.note("The camera stopped, so hand control is off. The learner can say: start the camera.")
            elif workers["vision"]:
                self.camera_was_on = True

    async def watch(self):
        while True:
            await asyncio.sleep(.2)
            try:
                await self.tick()
            except (ValueError, KeyError) as exc:
                log.warning("Voice setup step failed: %s", type(exc).__name__)

    async def close(self):
        if self.link_task is not None:
            self.link_task.cancel()
            await asyncio.gather(self.link_task, return_exceptions=True)
