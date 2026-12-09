# PACT analysis

Each row links what we know or assume about the situation to a concrete feature and to the way it is checked.
Survey results (see [README-survey.md](README-survey.md)) confirm or revise these rows; update the "Evidence" column
when the report is generated.

## People

| Observation | Design decision | Check |
|---|---|---|
| Learners range from beginners who do not yet know FDI numbering to final-year students | Bluetooth-identified level selects guidance depth, extra layer detail and quiz difficulty (hints vs. timer) | Two linked phones show different content for the same tooth |
| Demonstrators teach small groups | Presentation mode when two or more faces are seen: larger labels, private notes hidden | Three people in view switch the display |
| Most students have never used gesture control | Gesture guide, live fingertip trail, recognised-shape feedback with the DollarPy score, full mouse/keyboard path | First-time users complete the molar task |
| Hand sizes and drawing styles differ | "Teach your shapes" adds each learner's own circle, V and Z to the DollarPy templates | Recognition with taught shapes vs. references only |
| Mid-air interaction tires the arm ("gorilla arm") | Fatigue coach after 60 s of continuous manipulation | Banner appears; break keeps the scene |

## Activities

| Observation | Design decision | Check |
|---|---|---|
| Locate and isolate a tooth | FDI map and Atlas search | Find tooth 16 without help |
| Inspect form and tissues | Two-hand rotation and zoom, four tissue layers, air-drawn circle for the next layer | Visit every layer |
| Practise with instruments | Virtual mirror with a live reflection and an explorer with surface contact | Confirm the mirror placement |
| Check understanding | Eight-question molar quiz with immediate feedback and a leaderboard | Score saved per learner |
| Reflect and return later | Per-learner journal, locked to the identified phone | Notes never cross learners |

## Contexts

| Observation | Design decision | Check |
|---|---|---|
| Shared laptops in labs and libraries | Phone-as-key sign-in and lock when the phone leaves | Phone out of range locks the session |
| Learners step away mid-task | Presence from face/body/hands: pause after 4 s, resume on return | Scene and tool position kept |
| Viewing distance varies from desk to classroom | Distance estimated from face size; interface scales up when far | Chip and scale change when stepping back |
| Others may be looking at the screen | Audience detection hides private notes | Journal shows "Hidden while others are watching" |
| Study at night | Night theme after 21:00, shorter suggestions | Theme switches automatically |
| Camera privacy concerns | Frames never recorded; only coordinates and counts leave the vision process | Code review of `vision.py` |

## Technologies

| Observation | Design decision | Check |
|---|---|---|
| iPhones do not expose custom BLE services without a special app | Classic Bluetooth inquiry + BLE scan; the device address becomes the UserID; uncached service paging for presence | Real discovery on the demo laptop |
| A webcam is the only sensor most students have | MediaPipe Pose (33 points), Hand Landmarker (2 × 21 points), Face Detector, all on one camera | Live skeleton overlay |
| DollarPy's $P recogniser ignores stroke direction and is sensitive to proportions | Shapes that differ geometrically (○, V, Z), several authored proportions per shape, negative references and a margin rule | 100 % on synthetic circles/V/Z; lines rejected |
| Sensors and UI run as separate processes | Length-prefixed JSON over TCP for workers, WebSocket for the browser, stale/duplicate event rejection | Integration tests over real sockets |
| Sensors fail | Every gesture has a mouse/keyboard equivalent; pause/resume never replays old gestures | Disconnect tests |
