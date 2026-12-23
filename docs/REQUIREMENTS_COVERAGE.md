# Current requirements coverage

This is a software/evidence map, not a predicted grade. Human experiments are deliberately pending. Camera-based features need live validation on the presentation laptop.

| Requirement | Current software | Demonstration / evidence |
|---|---|---|
| Context-based CRUD | Persistent content keyed by learner level and tissue layer; create/read/update/reset, audit trail, undo reset | Tissue explorer → edit/save; change level/layer; reset/undo; demonstrator history |
| Context-awareness scenario | Profile depth, distance scaling, audience privacy, fatigue/absence, time, expression and attention rules | Compare profiles and inspect context banners; scenarios in `scenarios.md` |
| Display AR object | Responsive Three.js selected tooth over live JPEG; tracked mirrored object anchor | Workbench → AR view; general-object prop follows camera movement. 2D overlay scope is explicit |
| YOLO detection and tracking | Local YOLOv8n + persistent ByteTrack identity, person excluded as prop | Box/label/track ID in camera preview; capability chip and AR follow the target |
| $1 recognition for objects AND skeleton | Real 64-point $1 normalization + golden-section matching; captured wrist/object libraries | Teach circle/V/Z via wrist tools and Interaction lab; recognize; scene changes. $P finger/wave shortcuts are additional and labelled separately |
| Face identification User ID | YuNet detection + SFace embedding enrollment and confirmed profile matching | Enroll; sign out; leave view; return; User ID resolves |
| Facial expressions + adaptive UI | Smoothed rule-based expressions, hold times, simplified/expanded content and dismissible suggestions | Hold an expression; inspect mood chip and corresponding content/banner |
| Gaze heatmap + adaptive UI | Nine-point per-session affine calibration, 9×9 window heatmap, estimated point, actual specimen bounds and attention reminder | Interaction lab → calibrate → show heatmap. Raw eye-direction map remains explicitly distinguished |
| Five user experiments | Logger/protocol/empty data template ready | **Pending: five actual people. No human results supplied** |
| ANOVA results write-up | Two-condition repeated-measures ANOVA with participant means, effect size, CI, charts, printable report | `tools/analyze_experiment.py` uses real CSV when supplied; `--example` is visibly synthetic. **Real findings pending real measurements** |
| App heuristic evaluation | All ten Nielsen heuristics mapped to implemented behavior, severity, resolution and remaining limits | `interaction-lab-evaluation.md` is an inspection, not participant research |

## Verification sources

- `tests/test_interaction_lab.py and tests/test_paired_analysis.py`: $1 invariance/method, real command effects, calibration mapping/flow/rejection, screen-region attention and paired statistics vs SciPy paired t-test.
- `tests/test_yolo.py`: optional blank-frame model inference; persistent target selection; mirrored geometry; person exclusion; occlusion handling.
- Existing backend tests: identity, expressions, CRUD, protocol, sessions, hands, reports and isolated transport.
- `frontend/component-tests/lab.test.jsx`: rendered controls, emitted commands, calibration keyboard actions, heatmap cells and JPEG URL correctness. DOM-only tests do not render a GPU scene.
- `frontend/e2e/release.spec.js`: complete object/AR/calibration journeys using explicitly synthetic sensor events. Passed with synthetic input on Edge.

No live human-accuracy, clinical-accuracy or full rubric-completion claim is made from synthetic inputs or automated tests.
