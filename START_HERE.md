# DentaVerse — interaction lab

## Start on Windows

1. Open the repository folder.
2. Install **Python 3.12** and **Node.js 22.22.2 or 24.15+** (select “Add Python to PATH”).
3. Double-click **Start_Demo.bat**. Keep its terminal open. The first run installs packages; downloads the vision weights and builds the interface.
4. The browser opens at **http://127.0.0.1:8000**. Go to **Session setup → Start camera** to enable the full desktop vision pipeline. Open **Interaction lab** in the top bar.
5. To enable the original phone-gated sign-in journey, use **DentaVerse.bat** instead.

**Start_Demo.bat** starts in an explicitly labelled guest workspace; Face ID remains available. Use a cup, bottle or book for YOLO/AR/object gestures. No actual participant data, enrolled faces, saved camera frames or personal database is supplied.

## What changed

- True **$1 unistroke recognition** for both the body-wrist skeleton path and a tracked physical-object path. Optional finger air-drawing and palm-wave shortcuts retain their separate $P recognizer.
- **YOLOv8 + ByteTrack** tracks a persistent general-object target. Coordinates match the mirrored camera. Losing/changing the target cancels a capture.
- Repaired **video-overlay AR**: correct live JPEG background, selected tooth asset, responsive tracking alignment, model cleanup and optional model rotation. This is a 2D tracked overlay, not SLAM/world-pose AR.
- A new **Interaction lab** brings sensor availability, teach/recognize controls and recognized-command feedback together. Circle advances tissue, V confirms/reads, Z pauses.
- **Nine-point gaze calibration** maps eye direction to estimated window coordinates. A 9×9 rolling heatmap, point overlay and specimen-region attention feedback are available after calibration. Resize resets calibration; head/camera movement needs manual recalibration.
- Gaze updates now travel through the live preview protocol; missing faces no longer leave the eye-direction point stuck on old values.
- Improved teaching-content CRUD: explicit updates, character limits/counter, raw editable text without duplicated generated explanations, Escape to cancel, audit history and an undo action for reset.
- **Repeated-measures ANOVA** for the two-condition study: paired participant means, balance/duplicate validation, F/df/p, partial eta squared, a paired 95% confidence interval, assumption notes and a printable HTML report.
- Resumable participant timing logger with anonymous IDs, a consent check and balanced starting order. Real experiments remain for you to conduct.
- Updated heuristic inspection, rubric mapping, demonstration guide, model checksums and third-party notices.

## Present the project

Open **Interaction lab → Open the demonstration guide**, or open `docs/demo-guide.html` directly. The guide maps all requirements to an observable action. `docs/REQUIREMENTS_COVERAGE.md` is the current checklist; older papers/slides/log entries describe previous snapshots.

## Research commands

In a terminal opened in the project folder:

```powershell
.venv\Scripts\python.exe tools/run_user_study.py
.venv\Scripts\python.exe tools/analyze_experiment.py
```

The second command uses `data/user_study.csv` and requires five complete participants. Two trials per condition are averaged per participant; they are not counted as additional people. Output goes to `data/exports/experiment_report.html`; open it and use Print → Save as PDF.

For a **clearly labelled synthetic example only**:

```powershell
.venv\Scripts\python.exe tools/analyze_experiment.py --example
```

An empty CSV structure is supplied at `data/user_study_template.csv`. There are no human results to submit yet. See `docs/user-study-protocol.md` for the real study procedure.

## Checks and limitations

- Backend tests and actual model initialization were checked in a Linux environment. Frontend compilation and local React component checks were checked.
- Browser end-to-end test sources are included. The lab journeys passed in Edge with synthetic input. See PROGRESS.md for integration results.
- Live camera, real Face ID accept/reject rates, human gesture accuracy, gaze accuracy and the Windows launcher must be checked on your laptop. Code tests do not measure those.
- Webcam gaze and rule-based expression estimates are approximate; calibration-fit error is not independent gaze accuracy.
- General-purpose YOLO detects everyday props. It is not trained to identify dental instruments.
- Dental model attribution and the pending anatomy-review notice are preserved. Internal tissues and training warnings remain illustrative.

## Verify after installation

```powershell
.venv\Scripts\python.exe -m pytest -q
npm --prefix frontend run test:ui
npm --prefix frontend run build
npm --prefix frontend run test:e2e
```

Browser tests use isolated storage and ports. Install Microsoft Edge if unavailable. For macOS/Linux developer testing, the Playwright config also accepts Chromium and `DENTAVERSE_BROWSER_PATH` / `DENTAVERSE_BROWSER_CHANNEL` overrides.
