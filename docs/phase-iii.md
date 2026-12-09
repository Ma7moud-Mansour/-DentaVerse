# DentaVerse — Phase III

DentaVerse is a dental-anatomy workbench you control with your hands. A phone identifies the learner over Bluetooth,
the camera tracks the skeleton and both hands with MediaPipe, shapes drawn in the air are classified with DollarPy, and
every part talks over sockets. The interface adapts to who is using it, how far away they are, who else is watching,
whether they are present, how tired their arms are and what time it is.

## What changed since Phase II

| Area | Phase II | Phase III |
|---|---|---|
| Bluetooth | Needed a custom GATT app on the phone; never read a real UserID | Discovers an iPhone or Android phone directly (Classic Bluetooth inquiry + BLE). Link it once to a learner; afterwards the phone *is* the login. Presence watching locks the workspace when the phone leaves |
| DollarPy | Gestures needed mouse clicks to start and stop recording | **Air drawing**: point the index finger, draw ○ / V / Z, relax. Recognition is automatic. Strokes that are not commands are rejected. Users can teach their own versions |
| Context (2 marks) | Text changed only through a manual profile menu | Seven sensed contexts drive the interface (table below) |
| Wow | — | Welcome screen on phone sign-in, live context chips, voice narration, quiz with leaderboard, presentation mode, night theme, fatigue coach |
| Hands only | Mouse needed for every screen | The phone gate opens the workspace; the palm steers a pointer and a pinch clicks, drags and scrolls; on-screen keyboard; read-aloud through the laptop voice |
| Survey | 12 questions, no responses | One question spec generates a Google Form, an importer and a charted report |
| Figma | No Figma file | Real Figma file imported from the running app ([link](https://www.figma.com/design/5ZXEIdJmy5PgaRRs4icpdr)) + 12 screen exports |

## Rubric map

| Item | Marks | Where it is | How to show it |
|---|---:|---|---|
| Scenario | 1 | [scenarios.md](scenarios.md) | Walk through Scenario A live |
| PACT analysis | 1 | [research/PACT.md](research/PACT.md) | Each row links a finding to a feature |
| Survey & critical analysis | 1 | [research/README-survey.md](research/README-survey.md), [research/critical-analysis.md](research/critical-analysis.md) | Open the generated report |
| Figma interface | 1 | Figma file + [deliverables/figma-screens](../deliverables/figma-screens) | Compare a Figma frame with the running app |
| MediaPipe skeleton + DollarPy | 1 | `backend/workers/vision.py`, `backend/airdraw.py`, `backend/wave.py` | Body + 21-point hands on video; draw a circle → next layer |
| Bluetooth UserID + discover | 1 | `backend/workers/bluetooth.py`, `backend/storage.py` | Discover → link iPhone → "Welcome, <name>" with UserID |
| Socket programming | 1 | `backend/protocol.py`, `backend/app.py`, `backend/workers/client.py` | Workers ⇄ coordinator over length-prefixed TCP; browser over WebSocket |
| Content based on context | 2 | `backend/context.py`, `backend/engine.py` (`_sense`, `_presence`) | Step back, bring a friend, leave, return, link a second phone |

## Context → content

| Sensed context | Sensor | What changes |
|---|---|---|
| Whether a learner is identified | Bluetooth phone near the laptop | No phone → sign-in screen only; phone leaves → locked screen; several phones → choose who you are |
| Who the learner is | Bluetooth phone (UserID `DV-xxxxxx` from the device address) | Greeting, guidance depth, extra anatomy detail for experienced learners, quiz hints vs. 20-second timer, own journal and leaderboard entry |
| Phone presence | Bluetooth paging every 6 s | Phone leaves → workspace locks and pauses; returns → unlocks with "Welcome back" |
| Present at the desk | MediaPipe face + body + hands | Leave for 4 s → scene pauses and is kept; return → resumes automatically |
| Viewing distance | Face size → ≈ cm (proxemics) | Far → interface scales up 35 % and trims text; near → full detail |
| Audience | Two or more faces | Presentation mode: bigger labels, private notes hidden |
| Arm fatigue | Continuous mid-air manipulation | After 60 s, a "rest your arms" suggestion with Take a break / Keep going |
| Time of day | Local clock | Morning/afternoon/evening suggestions; night theme after 21:00 |

## Air drawing with DollarPy

Point with the right index finger (other fingers folded) to put the pen down, draw, then relax the hand to finish.

| Shape | Command |
|---|---|
| ○ circle | Next tissue layer (surface → enamel → dentin → pulp) |
| V | Confirm the mirror placement, or read the current layer aloud |
| Z | Pause |
| ↔ wave (open palm) | Next instrument |

Each stroke is scored per class with DollarPy's `$P` recogniser against authored references (several proportions per
shape) plus the learner's own taught shapes. A command is accepted only when it beats every other class, including
negative references (lines, zigzags, carets, hooks), by a clear margin. On 150 randomised synthetic strokes per shape:
circle, V and Z were recognised 100 %; lines and carets were rejected 100 %; zigzags and L-shapes were rejected 93 %.
Human accuracy should be measured with participants (see the evaluation plan in [gesture-evaluation.md](gesture-evaluation.md)).

## Demo script (8 minutes)

Everything below is done with the hands: palm = pointer, pinch = click.

1. **Identity.** The sign-in screen appears by itself. Link my phone → keep the iPhone on Settings → Bluetooth → This is my
   phone → type the name on the on-screen keyboard → Pair & sign in → tap Pair on the iPhone. The welcome screen shows
   the name, level and UserID. The context bar shows the phone.
2. **Skeleton.** Start camera → body and both hands appear on the live video. Continue with hand controls.
3. **Hands.** Open the first molar. Left fist rotates the tooth, right hand moves the mirror, both pinches zoom.
4. **DollarPy.** Point and draw a circle → layer changes. Draw a V → the layer is read aloud. Draw a Z → pause.
5. **Context.** Step back → text grows (distance chip changes). A friend leans in → presentation mode. Walk away →
   pause; come back → "Welcome back". Take the phone away (presence on) → locked.
6. **Second learner.** Link a second phone as Experienced → different guidance, deeper layer text, timed quiz, separate journal.
7. **Quiz.** Molar quiz → answer by pinching an option (keys 1–4 also work) → result saved to the leaderboard.
8. **Sockets.** Show `backend/protocol.py` framing and the worker status chips.

## Verification

- 189 Python tests (`.venv\Scripts\python.exe -m pytest -q`) and 16 browser tests (`npm --prefix frontend run test:e2e`) pass.
- Real hardware on the development laptop: Classic + BLE discovery found paired and nearby devices; linking a
  discovered device signed the learner in with the welcome screen; the camera worker ran with pose, hands and face models.
- An iPhone link and presence check, and live air-drawing trials, are part of the demo rehearsal.
