# Facial expression monitoring and the adaptive interface (Phase IV)

The camera reads the learner's facial expression and the interface adapts to the current emotion.

## Pipeline

| Step | Where | What happens |
|---|---|---|
| Sense | `backend/workers/vision.py` | MediaPipe **Face Landmarker** with blendshapes runs about 5 times a second |
| Summarise | `backend/expression.py` `summarise` | Nine features (0–1) from 52 blendshapes: smile, frown, brow down, inner brow up, jaw open, eyes closed, eyes wide, squint, mouth press. Only these numbers leave the worker, inside `POSE_FRAME.expression` |
| Smooth | `ExpressionTracker` | Moving average; an emotion must hold before it is published (happy 1 s, surprised 0.8 s, confused 2.5 s, sad 2 s, tired 1.2 s) so blinks and passing grins never repaint the screen |
| Classify | `classify` | Rule-based on Facial Action Coding System cues (table below). Tired uses duration: eyes held shut for over 1 s, or a yawn over 1.2 s |
| Adapt | `backend/context.py` `adaptation`, `content_for` | Banner, text depth, hint and visual mood (below) |

Only one face in view drives the mood; with two or more faces nothing changes (whose face would it be?).

## Emotion → interface

| Emotion | Cues | What the interface does |
|---|---|---|
| Confused | brows lowered (AU4), no smile | Simpler layer text (expert detail removed), a plain-language **Tip**, larger reading text, banner offering **Read it aloud** |
| Tired | eyes closing / yawning | Banner suggesting a break: **Take a break** pauses the scene; softer contrast |
| Happy | smile (AU12) | Encouragement and **Open the quiz**; the quiz entry is highlighted |
| Surprised | inner brow up (AU1+2) with wide eyes or open jaw | Extra detail about the current layer, even for beginners |
| Sad | mouth corners down (AU15) with inner brow up | Reassurance, simpler text and a tip |
| Neutral | — | No change |

Every suggestion can be dismissed (**I'm fine / Not now / Keep going**); that emotion's suggestion then stays quiet for
90 seconds while sensing continues. The context bar shows a mood chip, and the context `rule` string includes `mood:`.

## Setup

```powershell
.venv\Scripts\python.exe tools/download_expression_model.py
```

`tools/setup.ps1 -WithVision` and `DentaVerse.bat` download `face_landmarker.task` (MediaPipe, Apache 2.0). Without it the
camera works as before and no mood is shown.

## Verification

- `tests/test_expression.py` (12 tests): rules, blendshape summary, validation, hold times, blink vs tired, confused →
  simpler text + hint + banner, surprised → extra detail, dismissal, take-a-break, crowds ignored, camera loss, older
  workers without the model. Scores in these tests are **synthetic**.
- Live check on the development laptop: the worker streamed blendshape features and the coordinator classified a calm
  face as neutral.
- Still to do with people: try each expression with several learners and record how often the detected emotion matches
  what they report; tune thresholds from that.
