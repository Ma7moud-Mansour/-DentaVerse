# Runtime architecture

```mermaid
flowchart LR
  camera[Camera] --> vision[Python MediaPipe Pose worker]
  vision --> gestures[DollarPy and real template library]
  gestures -->|Framed TCP events| hub[Python coordinator]
  device[BLE peripheral] -->|GATT UserID| ble[Python Bluetooth worker]
  ble -->|Framed TCP events| hub
  hub <-->|WebSocket state and commands| ui[React and Three.js]
  hub <--> store[SQLite journal]
```

The coordinator is authoritative for the current workspace, context, profile and session. The two independent workers reconnect over loopback TCP, authenticate their event source by connection role, and receive current session and control-epoch context. The vision worker owns the camera and the real-template library. A bounded mirrored JPEG and its inferred points form one local preview update. Workers never buffer camera frames or sensor events across reconnects; video is not recorded.

## Local addresses

- Browser development: `http://127.0.0.1:5173`, Vite proxies `/api` and `/ws`.
- Coordinator HTTP/WebSocket: `127.0.0.1:8000`.
- Worker TCP: `127.0.0.1:8766`, configurable with `DENTAVERSE_TCP_PORT`.
- Isolated browser test ports: UI `5174`, coordinator `8001`, worker TCP `8767`; tests never reuse the workstation.
- Production UI build: `frontend/dist`, served by coordinator when it exists at startup.
- Persistent journal: `data/dentaverse.db` (ignored), configurable with `DENTAVERSE_DB`.
- Pose model: `models/pose_landmarker_lite.task` (ignored).
- Real gesture paths: `data/templates/gestures.json` (ignored).

The coordinator can launch either fixed worker through `WorkerSupervisor`; it never executes browser-supplied command text. Start/stop status and process ownership are visible in the UI. Normal shutdown closes owned processes before SQLite. An optional external worker remains supported. Pose previews use a separate lightweight browser channel, retain only the current frame in memory and never enter journal/workspace storage. Workspace checkpoints preserve drafts and controls across coordinator restarts; camera readiness and calibration are always reset.

## Why FastAPI does not replace the lab's socket programming

FastAPI/Uvicorn is used for exactly two things a raw socket cannot do inside a browser: serving the built
frontend over HTTP and terminating the browser's WebSocket connection (`backend/app.py`'s `/ws` route). It
is never used for the worker transport the Socket Programming lab actually grades. That transport
(`hub`<->`vision worker`/`bluetooth worker` in the diagram above) is hand-written `asyncio` TCP: a plain
`asyncio.start_server` listener in `backend/app.py`, `asyncio.open_connection` on the worker side
(`backend/workers/client.py`), and a length-prefixed JSON frame protocol in `backend/protocol.py`
(`read_frame`/`write_frame`) with no framework involved anywhere in that path. Removing FastAPI would only
remove the ability to serve the browser; it would not add or remove any socket programming, because none
of the socket programming depends on it. Every other lab library is used directly and unmodified for its
real purpose, not swapped for a framework equivalent: `mediapipe` for Pose/Hand/Face landmarking,
`dollarpy` for $1/$P recognition, `bleak` for BLE scanning/GATT reads, `ultralytics` (YOLO) for object
detection.

## Trust and scope

This is a local, single-operator coursework workstation, not an internet service or multi-tenant account system. Bind it to loopback only. Local workers are trusted processes. BLE selects an educational profile and is not an authentication system. The browser cannot impersonate a sensor source. Allowed browser WebSocket origins are the documented localhost development/production origins.

Because the coordinator intentionally maintains a single shared workstation session without user authentication or RBAC, exposing it behind a public reverse proxy (via `DENTAVERSE_EXTRA_ORIGINS`) means all visitors share that live session and can reach `/api/state`, `/api/report/{user_id}` (gated only by presentation/audience privacy mode), `/api/leaderboard.csv`, and context content edits. Treat any hosted deployment strictly as a public, non-sensitive coursework demo — never store real personal or clinical data on it.

The database assigns ownership from server profile state. Browser actions cannot submit their own role, checkpoints or journal owner. Context content is selected centrally, and each broadcast contains an authoritative state snapshot. The UI disables mutations after disconnect until another snapshot arrives.

## Failure handling

- Worker heartbeat every 5 seconds; framed reads time out after 20 seconds.
- A lost vision worker cancels calibration and pauses gesture mode.
- A recovered landmark stream does not automatically resume the session.
- Each pause, resume and input-mode change increments a control epoch. Captures from an older epoch cannot execute after recovery.
- A BLE read cannot silently replace an active unsaved workspace. The UI requests an explicit save/discard decision.
- Workers discard old pending commands on reconnect and do not buffer failed sensor events.
- Previewing a profile is explicitly manual; only the Bluetooth worker can assert a BLE identification event.

## First-delivery limits

A licensed University of Dundee external molar replaces the procedural placeholder. Runtime mirroring adapts the source's left molar to the right-sided activity; anatomy review and validation of the illustrative internal tissue views remain pending. Manual pointer gestures update the scene immediately and send bounded commands through server validation. The camera worker now runs Hand Landmarker for two 21-point hands alongside Pose on the same frame. Hand pose/motion signals are exposed for programmable bindings; recorded DollarPy paths retain their existing command route. The actual camera checks are documented in camera-verification.md and hand-tracking.md. Physical finger-signal validation and binding, BLE peripheral trials, participant research, editable Figma source and faculty asset review require separate evidence in the checklist.
