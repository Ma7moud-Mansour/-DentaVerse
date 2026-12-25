"""Local-only FastAPI coordinator, browser WebSocket and framed worker TCP."""
import asyncio
import copy
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from backend import assistant
from backend.browser_vision import validate_browser_detections
from backend.engine import Engine
from backend.hands import HandTracker
from backend.protocol import MAX_FRAME, Message, read_frame, write_frame
from backend.report import render_leaderboard_csv, render_progress_report
from backend.speech import Speaker
from backend.storage import Store
from backend.supervisor import WorkerSupervisor

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("dentaverse")
CONTROLS = {"ble_scan": "bluetooth", "ble_connect": "bluetooth", "ble_disconnect": "bluetooth", "bt_pair": "bluetooth",
    "draw_record": "vision", "draw_cancel": "vision",
    "vision_calibrate": "vision", "vision_hand": "vision", "capture_start": "vision", "capture_stop": "vision", "capture_cancel": "vision", "template_record": "vision"}
SERVICE_ACTIONS = {"vision_start": ("vision", True), "vision_stop": ("vision", False), "ble_start": ("bluetooth", True), "ble_stop": ("bluetooth", False)}


def allowed_origin(ws: WebSocket) -> bool:
    origins = {"http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:5174", "http://127.0.0.1:8000", "http://localhost:8000"}
    # Local-only by default (AGENTS.md: keep the server bound to loopback). A reverse-proxied
    # deployment opts in explicitly via this env var; it never widens the default allowlist.
    origins |= {o for o in os.environ.get("DENTAVERSE_EXTRA_ORIGINS", "").split(",") if o}
    return ws.headers.get("origin") in origins


class Hub:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.browsers: set[WebSocket] = set()
        self.workers: dict[str, asyncio.StreamWriter] = {}
        self.broadcast_lock = asyncio.Lock()
        self.closing = False
        self.jobs = set()
        self.worker_tasks = set()
        self.pending_pose = None
        self.pose_task = None
        self.context_dirty = False
        self.context_task = None
        self.service_locks = {source: asyncio.Lock() for source in ("vision", "bluetooth")}
        self.supervisor = WorkerSupervisor(ROOT, 8766, self.service_exit)
        self.speaker = Speaker()
        self.spoken = None
        self.engine.state["voice"]["available"] = self.speaker.available
        self.voice_client = None  # Only one browser window talks to the assistant at a time.

    async def narrate(self):
        """Read the current narration aloud on the laptop; clear it when the voice finishes."""
        narration, voice = self.engine.state["narration"], self.engine.state["voice"]
        if narration is None or not voice["enabled"]:
            if self.spoken is not None:
                self.spoken = None
                await self.speaker.stop()
            return
        if narration["id"] == self.spoken or not self.speaker.available:
            return  # Without a laptop voice the browser speaks it instead.
        self.spoken = narration["id"]
        lang = narration.get("lang", "en")
        spoken_text = narration.get("text_ar") if lang == "ar" and narration.get("text_ar") else narration["text"]
        if await self.speaker.say(spoken_text, lang=lang):
            task = asyncio.create_task(self._finish_narration(narration["id"], self.speaker.process))
            self.jobs.add(task)
            task.add_done_callback(self.jobs.discard)
        else:
            # No matching laptop voice (e.g., Arabic on Windows without an ar-* SAPI voice):
            # signal the browser to fall back to Web Speech API synthesis.
            narration["browser_fallback"] = True

    async def _finish_narration(self, narration_id, process):
        await process.wait()
        current = self.engine.state["narration"]
        if current and current["id"] == narration_id:
            self.engine.state["narration"] = None
            self.spoken = None
            await self.broadcast()

    async def service_exit(self, source, code, expected):
        service = self.engine.state["services"][source]
        service["managed"] = False
        if not self.engine.state["workers"][source]:
            service["status"] = "stopped" if expected or code == 0 else "error"
        if code != 0 and not expected:
            service["error"] = "Camera service could not start. Check camera access and setup, then retry." if source == "vision" else "Bluetooth service could not start. Check Bluetooth setup, then retry."
        await self.broadcast()

    async def service_action(self, source, start, payload):
        async with self.service_locks[source]:
            await self._service_action(source, start, payload)

    async def _service_action(self, source, start, payload):
        try:
            if start:
                await self.supervisor.start(source, payload.get("camera", 0))
                self.engine.state["services"][source]["managed"] = True
            else:
                writer = self.workers.get(source)
                if writer:
                    s = self.engine.state["session"]
                    await write_frame(writer, {"type": "command", "command": "shutdown", "payload": {}, "session_id": s["id"], "epoch": s["gesture_epoch"]})
                if self.supervisor.owns(source):
                    await self.supervisor.stop(source)
                elif writer:
                    for _ in range(60):
                        if source not in self.workers:
                            break
                        await asyncio.sleep(0.1)
                    else:
                        raise ValueError("The external service did not stop. Close its preview or terminal, then retry.")
                self.engine.state["services"][source].update(status="stopped", managed=False)
        except (OSError, ValueError, asyncio.TimeoutError) as exc:
            self.engine.state["services"][source].update(status="error", error=str(exc)[:300])
        await self.broadcast()

    async def broadcast(self):
        if self.closing:
            return
        async with self.broadcast_lock:
            if self.closing:
                return
            state = self.engine.snapshot()
            for ws in list(self.browsers):
                try:
                    await asyncio.wait_for(ws.send_json({"type": "state", "state": state}), 2)
                except Exception:
                    self.browsers.discard(ws)
                    try:
                        await ws.close()
                    except Exception:
                        pass
            s = state["session"]
            context = {"type": "context", "session_id": s["id"], "gesture_active": s["mode"] == "gesture" and not s["paused"], "epoch": s["gesture_epoch"], "hand": state["vision"]["dominant_hand"], "auto_wave": s["mode"] == "hand" and s["wave_enabled"] and not s["paused"] and s["screen"] == "workbench" and s["isolated"],
                **self.engine.worker_context()}
            for source, writer in list(self.workers.items()):
                try:
                    await write_frame(writer, context)
                except (OSError, asyncio.TimeoutError):
                    writer.close()

    async def dispatch(self, message: Message) -> dict:
        ack = self.engine.apply(message)
        if message.source == "vision" and message.type == "POSE_FRAME":
            session = self.engine.state["session"]
            if session["id"] != message.session_id or self.closing:
                return ack
            data = {
                "type": "pose",
                "session_id": session["id"],
                "pose": self.engine.state["vision"]["pose"],
                "hand_control": self.engine.state["hand_control"],
                "warning": copy.deepcopy(self.engine.state["warning"]),
                "gaze": self.engine.state["gaze"],
                "gaze_heatmap": self.engine.state["gaze_heatmap"],
            }
            for key in ("screen_gaze", "object", "object_control"):
                data[key] = copy.deepcopy(self.engine.state[key])
            if session["mode"] == "hand":
                data["session"] = copy.deepcopy(session)
            # Camera ingestion/ACK must never wait for a slow browser. Keep one
            # latest preview, not a queue of stale RGB frames and transformations.
            self.pending_pose = (session["gesture_epoch"], data)
            if self.pose_task is None or self.pose_task.done():
                self.pose_task = asyncio.create_task(self.flush_poses())
                self.jobs.add(self.pose_task)
                self.pose_task.add_done_callback(self.jobs.discard)
            if ack["status"] == "context":
                # Sensed context changed (presence, audience, distance, pause). Publish the full
                # state at most a few times per second, never blocking camera ingestion.
                self.context_dirty = True
                if self.context_task is None or self.context_task.done():
                    self.context_task = asyncio.create_task(self.flush_context())
                    self.jobs.add(self.context_task)
                    self.context_task.add_done_callback(self.jobs.discard)
                ack["status"] = "preview"
            return ack
        if message.source == "vision" and message.type == "FACE_SEEN":
            # Several face samples a second: publish only when identity or enrolment changed.
            if ack["status"] != "observed":
                await self.broadcast()
            return ack
        if message.type in SERVICE_ACTIONS and ack["status"] == "applied":
            source, start = SERVICE_ACTIONS[message.type]
            task = asyncio.create_task(self.service_action(source, start, message.payload))
            self.jobs.add(task)
            task.add_done_callback(self.jobs.discard)
            ack["status"] = "dispatched"
        target = CONTROLS.get(message.type)
        if target and ack["status"] == "applied":
            writer = self.workers.get(target)
            if writer is None and message.type != "vision_hand":
                raise ValueError(f"{target} worker is disconnected")
            if writer:
                await write_frame(writer, {"type": "command", "command": message.type, "payload": message.payload, "session_id": message.session_id, "epoch": self.engine.state["session"]["gesture_epoch"]})
                ack["status"] = "dispatched"
        await self.narrate()
        await self.broadcast()
        return ack

    async def flush_context(self):
        while self.context_dirty and not self.closing:
            self.context_dirty = False
            await self.broadcast()
            await asyncio.sleep(0.25)

    async def flush_poses(self):
        try:
            while self.pending_pose is not None and not self.closing:
                async with self.broadcast_lock:
                    epoch, data = self.pending_pose
                    self.pending_pose = None
                    session = self.engine.state["session"]
                    if data["session_id"] != session["id"] or epoch != session["gesture_epoch"]:
                        continue
                    for ws in list(self.browsers):
                        try:
                            await asyncio.wait_for(ws.send_json(data), 2)
                        except Exception:
                            self.browsers.discard(ws)
        finally:
            self.pending_pose = None

    async def monitor_hand_control(self):
        while not self.closing:
            await asyncio.sleep(0.2)
            if self.engine.expire_hand_tracking():
                pose = self.engine.state["vision"]["pose"]
                log.warning("Hand stream expired: age=%s, connected=%s", round(time.time()-pose["timestamp"], 4) if pose else None, self.engine.state["workers"]["vision"])
                await self.broadcast()

    async def handle_worker(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        source = None
        task = asyncio.current_task()
        self.worker_tasks.add(task)
        try:
            hello = await read_frame(reader, timeout=5)
            if hello.get("type") != "hello" or hello.get("source") not in {"vision", "bluetooth"} or hello.get("version") != 1:
                raise ValueError("Expected a version 1 worker hello")
            source = hello["source"]
            if source in self.workers:
                raise ValueError("This worker is already connected")
            self.workers[source] = writer
            self.engine.worker_status(source, True)
            self.engine.state["services"][source]["managed"] = self.supervisor.owns(source)
            await write_frame(writer, {"type": "welcome", "session_id": self.engine.state["session"]["id"], "hand": self.engine.state["vision"]["dominant_hand"]})
            await self.broadcast()
            while True:
                raw = await read_frame(reader)
                if raw.get("type") == "heartbeat":
                    await write_frame(writer, {"type": "heartbeat_ack"})
                    continue
                try:
                    message = Message.model_validate(raw)
                    if message.source != source:
                        raise ValueError("Worker cannot send another source's events")
                    ack = await self.dispatch(message)
                except (ValueError, TypeError, KeyError, ValidationError) as exc:
                    ack = {"type": "ack", "event_id": str(raw.get("event_id", ""))[:100], "status": "rejected", "error": str(exc)[:400]}
                    if source == "bluetooth" and raw.get("type") == "USER_IDENTIFIED":
                        self.engine.state["bluetooth"].update(status="error", error=str(exc)[:300])
                        await self.broadcast()
                    elif source == "vision" and raw.get("type") == "GESTURE_RECOGNIZED":
                        self.engine.state["last_gesture"] = {"name": "Rejected", "score": 0.0, "reason": str(exc)[:200]}
                        await self.broadcast()
                await write_frame(writer, ack)
        except (ValueError, OSError, asyncio.IncompleteReadError, asyncio.TimeoutError) as exc:
            log.info("Worker closed: %s", type(exc).__name__)
        finally:
            self.worker_tasks.discard(task)
            if source and self.workers.get(source) is writer:
                self.workers.pop(source, None)
                self.engine.worker_status(source, False)
                await self.broadcast()
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass


def create_app(db_path: str | Path | None = None, tcp_port: int | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store = Store(db_path or os.environ.get("DENTAVERSE_DB", ROOT / "data" / "dentaverse.db"))
        templates = os.environ.get("DENTAVERSE_OBJECT_TEMPLATES")
        app.state.hub = Hub(Engine(store, object_templates=templates) if templates else Engine(store))
        server = await asyncio.start_server(app.state.hub.handle_worker, "127.0.0.1", tcp_port if tcp_port is not None else int(os.environ.get("DENTAVERSE_TCP_PORT", "8766")))
        app.state.tcp_port = server.sockets[0].getsockname()[1]
        app.state.hub.supervisor.port = app.state.tcp_port
        await app.state.hub.speaker.warm()
        monitor = asyncio.create_task(app.state.hub.monitor_hand_control())
        app.state.hub.jobs.add(monitor)
        monitor.add_done_callback(app.state.hub.jobs.discard)
        try:
            yield
        finally:
            app.state.hub.closing = True
            for task in list(app.state.hub.jobs):
                task.cancel()
            await asyncio.gather(*list(app.state.hub.jobs), return_exceptions=True)
            await app.state.hub.supervisor.close()
            await app.state.hub.speaker.close()
            for writer in list(app.state.hub.workers.values()):
                writer.close()
            server.close()
            await server.wait_closed()
            tasks = list(app.state.hub.worker_tasks)
            if tasks:
                done, pending = await asyncio.wait(tasks, timeout=3)
                for task in pending:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            store.close()

    app = FastAPI(title="DentaVerse local coordinator", lifespan=lifespan)

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "version": "0.1.0", "workers": app.state.hub.engine.state["workers"]}

    @app.get("/api/state")
    async def state():
        return JSONResponse(app.state.hub.engine.snapshot())

    @app.get("/api/report/{user_id}", response_class=HTMLResponse)
    async def report(user_id: str):
        engine = app.state.hub.engine
        if engine.state["context"].get("audience"):
            raise HTTPException(
                status_code=403,
                detail="Private progress reports are hidden while others are watching.",
            )
        store = engine.store
        user = store.user(user_id)
        if user is None:
            raise HTTPException(status_code=404, detail="Unknown learner")
        return render_progress_report(user, store.quiz_history(user_id), store.journal(user_id))

    @app.get("/api/demo-guide", response_class=HTMLResponse)
    async def demo_guide():
        return HTMLResponse((ROOT / "docs" / "demo-guide.html").read_text(encoding="utf-8"))

    @app.get("/api/content-history/{context}/{layer}")
    async def content_history(context: str, layer: str):
        return JSONResponse(app.state.hub.engine.store.content_history(context, layer))

    @app.get("/api/leaderboard.csv", response_class=PlainTextResponse)
    async def leaderboard_csv():
        store = app.state.hub.engine.store
        names = {u["id"]: u["name"] for u in store.users()}
        rows = [{**row, "name": names.get(row["user_id"], "Former learner")} for row in store.leaderboard(limit=200)]
        return PlainTextResponse(render_leaderboard_csv(rows), headers={"Content-Disposition": "attachment; filename=dentaverse-leaderboard.csv"})

    @app.websocket("/ws")
    async def browser(ws: WebSocket):
        if not allowed_origin(ws):
            await ws.close(code=1008)
            return
        await ws.accept()
        hub = app.state.hub
        hub.browsers.add(ws)
        hub.engine.state["assistant"]["available"] = assistant.available()
        try:
            await ws.send_json({"type": "state", "state": hub.engine.snapshot()})
            while True:
                raw = await ws.receive_text()
                try:
                    if len(raw.encode("utf-8")) > MAX_FRAME:
                        raise ValueError("Message exceeds size limit")
                    message = Message.model_validate_json(raw)
                    if message.source != "ui":
                        raise ValueError("Browser messages must use UI source")
                    ack = await hub.dispatch(message)
                except (ValueError, TypeError, KeyError, ValidationError) as exc:
                    await ws.send_json({"type": "error", "error": str(exc)[:400]})
                    continue
                await ws.send_json(ack)
        except WebSocketDisconnect:
            pass
        finally:
            hub.browsers.discard(ws)

    @app.websocket("/ws/assistant")
    async def voice_assistant(ws: WebSocket):
        """Microphone audio in, assistant audio out. The API key never reaches the browser."""
        if not allowed_origin(ws):
            await ws.close(code=1008)
            return
        await ws.accept()
        hub = app.state.hub
        if not assistant.available() or hub.voice_client is not None:
            await ws.send_json({"type": "link", "status": "busy" if hub.voice_client is not None else "key"})
            await ws.close(code=1013)
            return
        hub.voice_client = ws
        lock = asyncio.Lock()

        async def deliver(send, data):
            async with lock:
                try:
                    await asyncio.wait_for(send(data), 5)
                except (WebSocketDisconnect, RuntimeError, OSError, asyncio.TimeoutError):
                    pass  # The receive loop below ends the session.

        session = assistant.VoiceAssistant(hub, lambda data: deliver(ws.send_json, data), lambda data: deliver(ws.send_bytes, data),
                                           endpoint=getattr(app.state, "voice_endpoint", assistant.ENDPOINT))
        watcher = asyncio.create_task(session.watch())
        try:
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("bytes"):
                    await session.audio(message["bytes"])
                elif message.get("text") == "speech_end":
                    await session.speech_end()
                else:
                    raise ValueError("Unknown voice message")
        except ValueError:
            await ws.close(code=1003)
        finally:
            hub.voice_client = None
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
            await session.close()

    @app.websocket("/ws/camera")
    async def browser_camera(ws: WebSocket):
        """Browser-camera bridge (EXTRA-AR-BRIDGE-01): the visitor's own camera and MediaPipe
        WASM hand detection stay in their browser; only the resulting 21-point landmark
        coordinates reach here. They are validated, then run through the same untouched
        backend.hands.HandTracker the local-machine camera worker uses, so the rest of the
        pipeline (validate_hands, HandControl, the hand-tracking-expiry monitor) is unchanged and
        unaware of where the detections came from. No raw image ever reaches this process."""
        if not allowed_origin(ws):
            await ws.close(code=1008)
            return
        hub = app.state.hub
        engine = hub.engine
        service = engine.state["services"]["vision"]
        if engine.state["workers"]["vision"] or service["managed"] or service["status"] in {"starting", "running", "stopping"}:
            # Accept first: a close() issued before accept() never reaches the browser as a
            # readable reason (WebSocket spec hides it for a handshake that never completed), so
            # the client would just see a generic connection failure. Sending a real "error"
            # message over an accepted socket reuses the client's existing error-display path.
            await ws.accept()
            await ws.send_json({"type": "error", "error": "Another device is already using the camera on this workbench. Try again once they stop it."})
            await ws.close(code=1013)
            return
        await ws.accept()
        service.update(status="starting", error=None)
        tracker = HandTracker()
        started = False
        last_frame = 0.0
        # A connection that goes quiet (laptop lid closed, Wi-Fi drop) can sit half-open for
        # minutes before the OS notices -- without this timeout that holds the single camera
        # slot (the check above) locked for everyone else on the workbench the whole time.
        STALE_TIMEOUT = 15.0
        try:
            while True:
                try:
                    raw = await asyncio.wait_for(ws.receive_text(), timeout=STALE_TIMEOUT)
                except asyncio.TimeoutError:
                    break
                if len(raw.encode("utf-8")) > MAX_FRAME:
                    await ws.send_json({"type": "error", "error": "Message exceeds size limit"})
                    continue
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    await ws.send_json({"type": "error", "error": "Invalid JSON"})
                    continue
                if payload.get("type") == "stop":
                    break
                if payload.get("type") != "hand_frame":
                    await ws.send_json({"type": "error", "error": "Unknown message type"})
                    continue
                now = time.monotonic()
                if now - last_frame < 1 / 20:
                    continue  # A runaway client must not out-pace the session it drives.
                last_frame = now
                try:
                    detections = validate_browser_detections(payload.get("detections"))
                    aspect = payload.get("aspect", 4 / 3)
                    if not isinstance(aspect, (int, float)) or not 0.3 <= aspect <= 3:
                        raise ValueError("Invalid aspect ratio")
                    hands = tracker.update(detections, now, aspect)
                except ValueError as exc:
                    await ws.send_json({"type": "error", "error": str(exc)[:200]})
                    continue
                if not started:
                    started = True
                    engine.worker_status("vision", True)
                    engine.state["capabilities"] = {"source": "browser", "yolo": False, "face_id": False, "expression": False, "gaze": False}
                    await hub.broadcast()
                session = engine.state["session"]
                message = Message(source="vision", type="POSE_FRAME",
                    payload={"hands": hands, "hand_tracking": True, "control_epoch": session["gesture_epoch"], "landmarks": []},
                    session_id=session["id"])
                try:
                    ack = await hub.dispatch(message)
                except (ValueError, TypeError, KeyError, ValidationError) as exc:
                    ack = {"type": "ack", "status": "rejected", "error": str(exc)[:400]}
                await ws.send_json(ack)
        except WebSocketDisconnect:
            pass
        finally:
            if started:
                engine.worker_status("vision", False)
            else:
                service.update(status="stopped", error=None)
            await hub.broadcast()

    if (ROOT / "frontend" / "dist").is_dir():
        app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True), name="frontend")
    return app


app = create_app()
