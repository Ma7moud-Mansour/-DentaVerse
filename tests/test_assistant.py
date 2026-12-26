"""Voice assistant against a local stand-in for Gemini Live. No real speech, key or Google call."""
import asyncio
import base64
import json
import time

import pytest
from websockets.asyncio.server import serve

from backend import assistant
from backend.app import Hub
from backend.engine import Engine
from backend.protocol import Message
from backend.storage import Store
from tools.bimanual_replay import _open_detection
from backend.hands import HandTracker


class FakeGemini:
    """Speaks the documented wire format: setup, realtimeInput, toolCall, toolResponse."""

    def __init__(self):
        self.received, self.headers, self.connections, self.refuse = [], [], [], None

    async def handle(self, ws):
        self.headers.append(ws.request.headers.get("x-goog-api-key"))
        self.path = ws.request.path
        self.received.append(json.loads(await ws.recv()))
        if self.refuse:
            await ws.close(1007, self.refuse)
            return
        self.connections.append(ws)
        await ws.send(json.dumps({"setupComplete": {}}).encode())
        async for raw in ws:
            self.received.append(json.loads(raw))

    async def say(self, message):
        await self.connections[-1].send(json.dumps(message))

    async def tool(self, name, **args):
        count = len(self.replies())
        await self.say({"toolCall": {"functionCalls": [{"id": f"c{count}", "name": name, "args": args}]}})
        await until(lambda: len(self.replies()) > count)
        return self.replies()[-1]["response"]

    def replies(self):
        return [r for m in self.received if "toolResponse" in m for r in m["toolResponse"]["functionResponses"]]

    def notes(self):
        return [m["realtimeInput"]["text"] for m in self.received if "text" in m.get("realtimeInput", {})]


async def until(check, seconds=3):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "Timed out"
        await asyncio.sleep(.01)


@pytest.fixture
async def voice(tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "ENV_FILE", tmp_path / ".env")
    for name in ("DENTAVERSE_VOICE", "DENTAVERSE_VOICE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    store = Store(tmp_path / "voice.db")
    hub = Hub(Engine(store, phone_gate=True))
    hub.started = []

    async def service(source, start, payload):  # Never opens a real camera.
        hub.started.append((source, start, payload))
    hub.service_action = service
    gemini, sent, played = FakeGemini(), [], []

    async def to_browser(data):
        sent.append(data)

    async def to_speaker(data):
        played.append(data)
    async with serve(gemini.handle, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        session = assistant.VoiceAssistant(hub, to_browser, to_speaker, endpoint=f"ws://127.0.0.1:{port}/live")
        session.gemini, session.sent, session.played = gemini, sent, played
        yield session
        await session.close()
    store.close()


async def connected(voice):
    await voice.audio(b"\x01\x00" * 640)
    await until(lambda: voice.link is not None)


def show_hands(voice, count):
    engine = voice.hub.engine
    if not engine.state["workers"]["vision"]:
        engine.worker_status("vision", True)
    detections = [_open_detection("left"), _open_detection("right")][:count]
    hands = HandTracker().update(detections, time.monotonic(), 4 / 3)
    s = engine.state["session"]
    engine.apply(Message(source="vision", type="POSE_FRAME", session_id=s["id"],
        payload={"hands": hands, "hand_tracking": True, "control_epoch": s["gesture_epoch"], "landmarks": []}))


async def test_speech_opens_the_connection_and_the_key_stays_in_a_header(voice):
    await connected(voice)
    await voice.speech_end()
    await until(lambda: len(voice.gemini.received) >= 3)
    setup, audio, end = voice.gemini.received[:3]
    assert setup["setup"]["model"] == "models/gemini-4-live"
    assert setup["setup"]["generationConfig"] == {"responseModalities": ["AUDIO"],
        "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Iapetus"}}}}
    assert base64.b64decode(audio["realtimeInput"]["audio"]["data"]) == b"\x01\x00" * 640
    assert end == {"realtimeInput": {"audioStreamEnd": True}}
    assert voice.gemini.headers == ["test-key"] and "test-key" not in voice.gemini.path
    assert "test-key" not in json.dumps(voice.sent) + json.dumps(voice.hub.engine.snapshot())


async def test_nothing_works_before_the_greeting(voice):
    await connected(voice)
    result = await voice.gemini.tool("open_tooth", number=16)
    assert result["ok"] is False and "Hello DentaVerse" in result["error"]
    assert voice.hub.started == [] and voice.stage == "hello"


@pytest.mark.parametrize("heard", ["Hello DentaVerse", "hello denta verse.", "Hallo, Dentavers", "أهلا دينتافيرس", "هالو دنتا فيرس"])
async def test_the_greeting_starts_the_python_camera_even_without_a_function_call(voice, heard):
    await connected(voice)
    for part in (heard[:7], heard[7:]):
        await voice.gemini.say({"serverContent": {"inputTranscription": {"text": part}}})
    await until(lambda: voice.hub.started)
    assert voice.hub.started == [("vision", True, {"camera": 0})]
    assert voice.stage == "camera"


async def test_other_speech_does_not_start_the_camera(voice):
    await connected(voice)
    await voice.gemini.say({"serverContent": {"inputTranscription": {"text": "I went to the dentist, hello"}}})
    await voice.gemini.say({"serverContent": {"turnComplete": True}})
    await until(lambda: {"type": "turn_end"} in voice.sent)
    assert voice.hub.started == [] and voice.stage == "hello"


async def test_guided_start_then_instruments_by_voice(voice):
    await connected(voice)
    assert (await voice.gemini.tool("begin_session"))["ok"]
    show_hands(voice, 1)
    await voice.tick()
    assert voice.stage == "hands"
    show_hands(voice, 2)
    await voice.tick()
    voice.both_since -= 1
    show_hands(voice, 2)
    await voice.tick()
    state = voice.hub.engine.state
    assert voice.stage == "ready" and state["identity_source"] == "voice_guest"
    await until(lambda: any("which tooth" in note for note in voice.gemini.notes()))

    show_hands(voice, 2)
    opened = await voice.gemini.tool("open_tooth", number=36)
    assert opened["ok"], opened
    assert state["session"]["selected_tooth"] == "fdi_36" and state["session"]["mode"] == "hand"
    assert (await voice.gemini.tool("set_tool", tool="mirror"))["state"]["tool"] == "mirror"
    assert (await voice.gemini.tool("show_layer", layer="pulp"))["state"]["layer"] == "pulp"
    lesson = await voice.gemini.tool("get_lesson")
    assert "canals" in lesson["text"] and "pending" in lesson["caution"]
    for _ in range(5):
        zoomed = await voice.gemini.tool("zoom", direction="in")
    assert zoomed["ok"] and zoomed["state"]["zoom"] == 1.8
    for _ in range(8):
        assert (await voice.gemini.tool("rotate", direction="right"))["ok"]


@pytest.mark.parametrize("name,args", [("sign_out", {"confirm": True}), ("content_delete", {}), ("close", {}), ("set_tool", {"tool": "drill"}),
                                       ("set_tool", {}), ("open_tooth", {"number": 99}), ("zoom", {"direction": "sideways"})])
async def test_unknown_or_invalid_calls_are_refused(voice, name, args):
    voice.state["assistant"]["stage"] = "ready"
    await connected(voice)
    before = json.dumps(voice.state["session"])
    assert (await voice.gemini.tool(name, **args))["ok"] is False
    assert json.dumps(voice.state["session"]) == before


async def test_a_one_handed_learner_can_skip(voice):
    await connected(voice)
    await voice.gemini.tool("begin_session")
    show_hands(voice, 1)
    await voice.tick()
    assert (await voice.gemini.tool("finish_setup"))["state"]["setup"] == "ready"


async def test_a_guest_never_opens_a_learners_restored_work(voice):
    engine = voice.hub.engine
    engine._identify("DV-STUDENT-01", "manual_preview")
    engine.state["session"].update(note="private reflection", selected_tooth="molar_16")
    engine.state["identity_source"] = "restored_session"
    await voice._enter()
    assert engine.state["profile"]["id"] == "guest" and engine.state["session"]["note"] == ""
    engine._switch("DV-STUDENT-01", "manual_preview")
    assert engine.state["session"]["note"] == "private reflection"


async def test_a_locked_workspace_ignores_the_assistant(voice):
    voice.state["assistant"]["stage"] = "ready"
    voice.state["locked"] = {"user": "Learner", "device_name": "Phone"}
    await connected(voice)
    assert (await voice.gemini.tool("resume"))["ok"] is False
    with pytest.raises(ValueError):
        await voice.act("guest_enter")


async def test_signing_out_returns_to_the_greeting_with_a_new_conversation(voice):
    await connected(voice)
    await voice.gemini.say({"sessionResumptionUpdate": {"resumable": True, "newHandle": "old"}})
    await until(lambda: voice.handle == "old")
    voice.state["assistant"]["stage"] = "ready"
    await voice.tick()
    await voice.act("sign_out", confirm=True)
    await voice.tick()
    assert voice.stage == "hello" and voice.handle is None


async def test_silence_closes_the_connection_and_speech_resumes_it(voice):
    await connected(voice)
    await voice.gemini.say({"sessionResumptionUpdate": {"resumable": True, "newHandle": "h1"}})
    await until(lambda: voice.handle == "h1")
    voice.last_activity -= assistant.IDLE_CLOSE + 1
    await voice.tick()
    await until(lambda: voice.link is None and voice.link_task.done())
    assert voice.sent[-1] == {"type": "link", "status": "idle"}
    await connected(voice)
    setups = [m["setup"] for m in voice.gemini.received if "setup" in m]
    assert setups[1]["sessionResumption"] == {"handle": "h1"}


@pytest.mark.parametrize("reason,status", [("API key not valid.", "key"), ("You exceeded your current quota", "quota"), ("Internal", "offline")])
async def test_refusals_are_explained_and_not_hammered(voice, reason, status):
    voice.gemini.refuse = reason
    await voice.audio(b"\x01\x00" * 640)
    await until(lambda: {"type": "link", "status": status} in voice.sent)
    await voice.audio(b"\x01\x00" * 640)
    await asyncio.sleep(.05)
    assert len(voice.gemini.headers) == 1


async def test_reply_audio_and_captions_reach_the_browser(voice):
    await connected(voice)
    await voice.gemini.say({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"data": base64.b64encode(b"\x05\x00").decode()}}]},
                                              "outputTranscription": {"text": "Hi"}}})
    await until(lambda: voice.played == [b"\x05\x00"])
    await until(lambda: {"type": "caption", "who": "assistant", "text": "Hi"} in voice.sent)


def test_only_free_models_and_a_present_key_enable_the_assistant(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    monkeypatch.setattr(assistant, "ENV_FILE", env)
    for name in ("GEMINI_API_KEY", "DENTAVERSE_VOICE", "DENTAVERSE_VOICE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert not assistant.available()
    env.write_text("GEMINI_API_KEY=\n")
    assert not assistant.available()
    env.write_text("GEMINI_API_KEY=abc\n", encoding="utf-8-sig")
    assert assistant.available()
    env.write_text("GEMINI_API_KEY=abc\nDENTAVERSE_VOICE_MODEL=some-paid-model\n")
    assert not assistant.available()
