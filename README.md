# DentaVerse

[Interaction lab and study guide](START_HERE.md) · [Phase IV coverage](docs/REQUIREMENTS_COVERAGE.md) · [Updated heuristic review](docs/interaction-lab-evaluation.md)

A dental-anatomy workbench you control with your hands. Your phone signs you in over Bluetooth, MediaPipe tracks your
skeleton and both hands, shapes you draw in the air are recognised with DollarPy, and the interface adapts to who you
are, how far away you sit, who else is watching, whether you are at the desk, how tired your arms are and the time of day.

**Phase III overview, rubric map and 8-minute demo script: [docs/phase-iii.md](docs/phase-iii.md).**

| | |
|---|---|
| Phone as key | The workspace opens only for a learner identified by their phone. Discover an iPhone, pair it from inside DentaVerse and link it once; afterwards it signs them in with a welcome screen and locks the workspace when it leaves |
| Hands only | No mouse needed: the palm moves an on-screen pointer and a thumb–index pinch clicks, drags and scrolls; an on-screen keyboard enters names |
| Voice start | Say "Hello DentaVerse" to start the camera, then ask for teeth, instruments and layers. Needs a free Google AI Studio key. [Setup and privacy](docs/voice-assistant.md) |
| Air drawing | Point your index finger and draw ○ (next layer), V (confirm / read aloud) or Z (pause); classified by DollarPy, accidental strokes rejected |
| Face as key | Enrol a face once (five samples, stored as a 128-number signature, never a picture); the camera then signs that learner in. [How it works](docs/face-identification.md) |
| Emotion-aware | The camera reads facial expressions (MediaPipe blendshapes): confused → simpler text, a tip and read-aloud; tired → break; happy → quiz challenge; surprised → extra detail. [How it works](docs/facial-expression.md) |
| Context-aware | Proxemic scaling, presentation mode for audiences, auto-pause when you leave, fatigue coach, night theme, level-based content |
| Learning | Two-hand 3D molar control, virtual mirror and explorer, tissue layers, voice narration, molar quiz with leaderboard, per-learner journal |
| Research | One question spec → Google Form (Apps Script), importer and charted report ([guide](docs/research/README-survey.md)) |
| Design | [Figma file](https://www.figma.com/design/PxDcuNeG57IsMc7UtAHxIx) (editable 17-frame file matching `design-spec.json`), plus [screen exports](deliverables/figma-screens) |

## Track implementation

- [Execution checklist in Arabic](IMPLEMENTATION_PLAN.md)
- [Progress and verification log](PROGRESS.md)
- [Rubric evidence and outstanding real-world checks](docs/evidence.md)
- [Phase II submission map and actual remaining evidence](docs/phase-ii-submission.md)
- [Anonymous survey form](http://127.0.0.1:8000/research/survey.html) and [Android BLE setup](docs/android-ble-setup.md)

Completed code and automated checks do not imply completed participant research, live camera/BLE validation, editable Figma work or anatomical review. The external specimen uses a licensed University of Dundee model, mirrored for the right-sided activity. Internal tissue views remain illustrative. [Model attribution and adaptations](frontend/public/models/ATTRIBUTION.md).

## Quick start on Windows

Use Python 3.12 and Node.js 22.22.2 or 24.15+ or a newer supported LTS.

**One click:** double-click `DentaVerse.bat` in the repository folder. The first run installs everything (including the camera models); later runs rebuild the interface only when its source changed, then start the server and open the browser by themselves. Keep the window open while you use DentaVerse and close it to stop. To start without the phone sign-in, run `DentaVerse.bat nophone`.

Or step by step, in PowerShell in the repository:

```powershell
powershell -File tools/setup.ps1
powershell -File tools/run.ps1
```

Open http://127.0.0.1:8000. DentaVerse starts Bluetooth and the camera by itself and shows **Sign in with your phone**: raise your right hand, move your palm to steer the pointer and pinch thumb and index finger to click. First time: **Link my phone** → on the iPhone open Settings → Bluetooth and stay on that screen (an iPhone is only discoverable there; DentaVerse keeps searching and says when it sees a hidden iPhone nearby) → choose it → type your name on the on-screen keyboard → **Pair & sign in** → tap **Pair** on the iPhone. Afterwards the phone near the laptop signs you in; taking it away locks the workspace. To run without the phone gate (for example for browser tests), set `DENTAVERSE_PHONE_GATE=0` before starting the server.

Read aloud speaks through the laptop's own voice (Windows speech), so it works in any browser.

Without the gate the default is a clearly labelled manual guest workspace; no sensors are fabricated. Choose Anatomy atlas → Inspect specimen. Drag the tooth to rotate, scroll over it to zoom, and drag the selected instrument or its circular grip to move it. Focus the viewer and use arrow keys to rotate, or +/- to zoom. Sliders remain available. Then Finish & review → Save reflection → Open journal.

Preferences includes **Manual profile preview** to inspect beginner, experienced and demonstrator content. This is explicitly manual and does not count as Bluetooth evidence. Profile changes preserve ownership and request a decision if an activity is unsaved.

### Enable the real camera and Bluetooth workers

To control the tooth directly, open a specimen and select **Enable hand controls**. Show an open palm, then grip/pinch and move to rotate. With Mirror/Explorer selected, a left fist rotates/rolls the tooth; left-hand depth does not zoom; the right hand moves the instrument in XYZ and tilts it. Both grips can work simultaneously. In every tool mode, pinch with both hands and spread to zoom in or bring them together to zoom out; this suspends both object grabs. The mirror renders an actual scene reflection; surface constraints keep instruments outside the visible tooth. Explorer highlights mesh contact and allows temporary surface marks. Movement sensitivity starts at a calmer 55% and is adjustable. Wave the open right palm side to side twice to cycle No instrument → Mirror → Explorer → Probe → No instrument through DollarPy; the selected tool button also removes that instrument. [Wave guide and reference provenance](docs/wave-control.md). Open your hand to release. The camera and feedback appear beside the tooth; mouse transforms are disabled until **Use mouse & keyboard** is selected. [Control guide and verification](docs/hand-controls.md).

The camera tracks both hands and all fingers using a separate Hand Landmarker: **21 points per hand**, left/right colors, open-palm/fist/pinch readouts and palm roll. Hands is the default overlay; select Body or Both for the required Pose skeleton. Hand signals appear without shoulder calibration. [Hand tracking and programmable signals](docs/hand-tracking.md). Recorded DollarPy wrist paths retain their separate calibration and command flow.

```powershell
powershell -File tools/setup.ps1 -WithVision
powershell -File tools/run.ps1
```

Open **Session setup → Start camera**. The page displays live camera video with body points over the same mirrored frame. Video and coordinates travel only through the local coordinator; frames are kept in memory and are not recorded. Saved gesture templates contain coordinate paths only. Choose your preferred hand, keep both shoulders and that wrist in frame, and select **Calibrate position**. Hold your upper body still until stable calibration completes, then enter gesture mode. Stop camera releases the camera and returns to manual input. The camera index selector can try other attached cameras.

Select **Start Bluetooth service**, then **Discover devices** when ready. A compatible BLE peripheral must advertise the [documented service](docs/ble-peripheral.md); starting the service alone does not scan. Collect actual movement templates before gesture recognition; none are shipped as fake captures. See the [collection and evaluation procedure](docs/gesture-evaluation.md). The optional `-Vision -Bluetooth` launcher flags remain available for terminal use; `-Vision` opens an additional local camera preview.

Before a live trial, `python tools/check_vision_runtime.py` verifies model/API initialization on a blank image without opening the camera. Run `.venv\Scripts\python.exe -m pip check` to verify the full installation. A successful blank-image check is not evidence of live tracking.

For a bounded real-camera diagnostic, stop any active camera service first, then run `.venv\Scripts\python.exe tools/check_camera_runtime.py --camera 0`. This opens a separate coordinator with isolated storage and an ephemeral TCP port, prints landmark-count/status metadata for 15 previews, and releases the camera. It does not record images, save templates, calibrate a participant or measure gesture accuracy. See the [observed hardware check](docs/camera-verification.md).

### Development

Run these commands in separate terminals from the repository root:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
npm.cmd --prefix frontend run dev
# Optional real workers:
.venv\Scripts\python.exe -m backend.workers.bluetooth
.venv\Scripts\python.exe -m backend.workers.vision --camera 0
```

Development UI: http://127.0.0.1:5173. The browser uses WebSocket; independent workers use framed TCP on port 8766. The release UI build is served directly by the coordinator after `npm.cmd --prefix frontend run build` and a server restart.

## Verify

```powershell
.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:e2e
```

Browser tests use Microsoft Edge, a separate ignored SQLite database, and dedicated ports 5174/8001/8767. They never reuse the user's running workstation. Install Edge if unavailable, or run `npx playwright install msedge` from `frontend`. The Python integration suite starts an isolated coordinator process with temporary storage and **synthetic** sensor messages to verify actual TCP/WebSocket transport.

## Files and configuration

- `backend/`: coordinator, context engine, storage, protocol, classifier and sensor workers.
- `frontend/`: interface, licensed molar surface, internal tissue illustrations and browser tests.
- `docs/`: requirements, scenarios, PACT, research materials, architecture and evidence.
- `tools/`: setup, run and official model-download tools.
- `DENTAVERSE_DB`: optional SQLite file path; default `data/dentaverse.db`.
- `DENTAVERSE_TCP_PORT`: optional coordinator worker port; default `8766`. Pass the same `--port` to manually launched workers.

Runtime databases, sensor templates, models, camera material and local review files are ignored by Git. Keep this local coursework server bound to `127.0.0.1`; the coordinator is a single-session local workstation without multi-tenant authentication or RBAC (BLE profile selection is not a production authentication service), so any reverse-proxied public demo shares one live workspace and must never hold sensitive personal or clinical data.

## Troubleshooting

- **Opening your workbench stays visible:** start the coordinator and verify `/api/health`.
- **Camera unavailable:** check OS permissions, close other camera apps, try another `--camera` index, and verify the model was downloaded.
- **No BLE device found:** advertise the exact service UUID; normal Bluetooth discoverability is insufficient.
- **No gesture match:** calibrate and collect genuine V, circle and Z templates. Tune the initial threshold against held-out captures.
- **Tracking recovered but paused:** explicitly Resume or choose manual controls; recovery never replays old gestures.
- **Certificate validation during install:** the setup helper requests Node's system certificate store. Fix local CA trust rather than disabling certificate validation.

See [architecture](docs/architecture.md), [protocol](docs/protocol.md), [design handoff](docs/design-handoff.md), and [asset provenance](docs/assets.md).
