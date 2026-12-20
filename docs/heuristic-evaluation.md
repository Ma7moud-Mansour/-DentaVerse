# Heuristic evaluation (Nielsen's 10 heuristics)

Expert inspection of the implemented interface (`frontend/src/`), not a user test. Severity: 0 = not a problem, 1 = cosmetic, 2 = minor, 3 = major, 4 = catastrophic (Nielsen's 0-4 scale). Each row cites the file/behavior inspected.

## 1. Visibility of system status

- **Good.** `App.jsx` shows live Bluetooth/camera/connection state, calibration progress, tracking-lost banners, and a `gaze` dot plus the new gaze heatmap overlay (`PosePreview.jsx`) so the learner can see exactly what the system currently senses.
- **Good.** `ContextLayer.jsx`'s mood chip and `adaptation()`'s banners (audience, fatigue, locked, distracted-gaze) surface *why* the interface changed, not just that it changed.
- Gap (severity 2): the gaze heatmap has no legend — a first-time viewer cannot tell what the orange tint means without reading this document or the code. *Fix:* a one-line caption under the camera preview ("Orange = where you looked most").

## 2. Match between system and the real world

- **Good.** FDI 16 nomenclature, enamel/dentin/pulp layer names and depth text (`backend/context.py`) use real dental terminology at a level appropriate to the selected learner profile (beginner/experienced/demonstrator).
- **Good.** Tool names (mirror, explorer) and their on-screen behavior match their real-world dental-mirror/explorer-probe analogues.
- Gap (severity 1): "FDI 16" is shown before it is ever explained inline for a first-time beginner; the explanation exists only in the beginner prompt text, which can be missed if dismissed quickly.

## 3. User control and freedom

- **Good.** `confirm_identity`/`cancel_identity` (profile switch), `face_cancel` (abort enrollment/sign-in), `content_delete` ("Reset to default" in the new content editor) and `dismiss_emotion` all give an explicit way back out of a state the learner entered.
- **Good.** Pause/resume is modeled as first-class state (`session.paused`, `pause_reason`) rather than an implicit side effect.
- Gap (severity 2): there is no in-UI "undo" after `content_delete` — the stored override is gone immediately, not soft-deleted. *Fix, if this proves to matter in practice:* keep the last version for one session instead of hard-deleting on the first click.

## 4. Consistency and standards

- **Good.** One `button`/`text-button`/`button-row` CSS vocabulary (`styles.css`) used across `IdentityPanel.jsx`, `FacePanel.jsx`, `Quiz.jsx` and the new content editor — the new CRUD form reuses it rather than inventing new classes.
- Gap (severity 1): `FaceIdPanel`'s pattern (sign-in / forget) and the new inline content editor (edit / reset) use the same visual language but different verbs ("Forget" vs. "Reset to default") for what is conceptually the same action (clear a stored override). Low impact since they act on different data, but worth a shared term if the project grows another "stored override" surface.

## 5. Error prevention

- **Good.** Server-side validation rejects malformed state before it reaches the engine (`backend/protocol.py`'s `check_fresh`, `Engine._pose`'s per-field clamps, `content_create`'s level/layer whitelist) — the client cannot send a value the server will silently misinterpret.
- **Good.** `confirm_identity` requires an explicit `discard: true` before switching away from an unsaved session, preventing silent data loss.
- Gap (severity 2): the content editor's `textarea` has no character counter even though the server truncates at 4000 characters (`content_create`/`content_update` in `engine.py`) — a long paste is silently cut, which the author only discovers after saving.

## 6. Recognition rather than recall

- **Good.** The layer explorer always shows the current layer's title and text inline (no need to remember what "enamel" meant from a previous screen); the tool-help text changes to describe exactly the active tool and control mode (`context.content_for`'s `tool_help`).
- **Good.** The journal (saved sessions) lists prior reflections with their save timestamp, so returning learners do not need to recall what they wrote.
- Gap (severity 1): the three recovery-reason banners (`away`, `tracking`, default) use different phrasing for a similar situation ("stepped away" vs. "interrupted" vs. "retained"); a learner recovering twice in a session sees inconsistent wording for what is functionally the same "come back and resume" message.

## 7. Flexibility and efficiency of use

- **Good.** The same validated actions serve both manual controls and gesture/voice paths (`docs/requirements.md`'s stated acceptance criterion, confirmed in `engine.py`'s single `apply()` dispatch) — an experienced user is not forced through a slower path than a beginner.
- **Good.** Keyboard shortcuts (`Keyboard.jsx`) and the hand-pointer toggle (`HandPointer.jsx`) give two independent fast paths to the same actions.
- Gap (severity 1): the new content editor has no keyboard shortcut (e.g., `Esc` to cancel) — it currently requires a mouse/pointer click on "Cancel".

## 8. Aesthetic and minimalist design

- **Good.** `adaptation()`'s `compact`/`simplify` flags intentionally shorten prompts and hide secondary detail under load conditions (far zone, audience, confused/sad mood) rather than always showing everything.
- Gap (severity 2): with Face ID, expression, gaze and the new content editor all live in the same identity/camera area, the "Sign in with your phone" panel (`IdentityPanel.jsx`) now sits above a fairly dense stack of camera-derived panels (`FacePanel.jsx`, mood chip, gaze dot/heatmap). None of it is wrong individually, but a first-time viewer gets a lot at once before they have selected a tooth. *Fix, if confirmed in a real session:* collapse the Face ID/camera-derived panels behind a single "Camera features" disclosure until the camera is actually running.

## 9. Help users recognize, diagnose, and recover from errors

- **Good.** Server errors are raised as `ValueError` with a specific, human-readable message (e.g. `"Explicitly confirm switching away from the current session"`, `"Title and body are required"`) rather than a generic failure, and the frontend surfaces `error`/`clearError` from `useWorkbench`.
- **Good.** `docs/camera-verification.md` and the `camera_unavailable` tracking status distinguish "camera never opened" from "camera stopped mid-session", so the learner is told which recovery step actually applies.
- Gap (severity 2): `content_create`/`content_update`'s validation errors ("Title and body are required") are raised engine-side but the content editor form uses native `required` HTML attributes, so in practice the engine-side message is rarely seen by a learner using the provided form — only by a client that bypasses it. Low risk today since there is one client, but worth keeping in mind if a second client is ever added.

## 10. Help and documentation

- **Good.** In-context help is preferred over a separate manual: `tool_help`, `hint` (confused learners), quiz hint toggles, and `docs/requirements.md`/`docs/scenarios.md` as the source of truth for what each screen is supposed to do.
- Gap (severity 1): there is no in-app explanation of the gaze heatmap or the Face ID privacy model (only a number, never an image, leaves the camera process) beyond the `FacePanel.jsx` copy and `docs/face-identification.md` — a learner who wants to know *why* a gaze dot is being tracked at all has to ask a demonstrator rather than find it in the UI itself.

## Summary

No severity-4 (catastrophic) issues found. Two severity-3-adjacent items worth prioritizing if this evaluation is acted on: the undocumented gaze-heatmap legend (#1) and the growing density of camera-derived panels competing for attention before the learner has done anything yet (#8). Everything else is a severity 1-2 polish item, not a blocker to the core identify -> inspect -> explore -> save journey.
