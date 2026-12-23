# Heuristic evaluation of the updated DentaVerse interface

Method: source-based inspection against Nielsen's ten usability heuristics. This is a developer inspection, not an independent expert panel or five-user experiment. Severity: 0 none, 1 cosmetic, 2 minor, 3 major, 4 catastrophic. The original interface design and specimen attribution are retained.

| Heuristic | App-specific evidence | Finding / change | Remaining issue and severity |
|---|---|---|---|
| 1. Visibility of system status | Connection banner, camera/identity state, Interaction lab capability chips and capture point count | Sensor availability now distinguishes inactive features; live gaze/object/capture updates are transported to the interface | Browser-only hands cannot supply desktop face/YOLO features; the lab explains this (1) |
| 2. Match with the real world | Tooth names, tissue terminology, mirror/explorer controls | Circle → next tissue; V → confirm/read; Z → pause. The same vocabulary is used for object and wrist $1 gestures | Everyday props are used as controllers; YOLO does not recognize dental instruments (1) |
| 3. User control and freedom | Cancel capture/calibration, explicit resume, identity confirmation, content reset | Added undo-reset, Escape to cancel editing/calibration, and persistent-scene recovery. A lost/changed object cancels the current path | Undo reset is available only while the current page holds the deleted content; it is not a permanent recycle bin (2) |
| 4. Consistency and standards | Shared button styles, status labels and context actions | $1 wrist/object controls are explicitly labelled. Optional $P finger and wave controls remain separate | Some original interface copy remains English when Arabic is selected; some lab diagnostics remain in English (2) |
| 5. Error prevention | Whitelisted commands, fresh-session checks, object track continuity, calibration quality checks | Content length limits/counter prevent hidden truncation; constant/invalid calibration and duplicate/unbalanced research rows are rejected | Webcam head motion can degrade an accepted calibration; users must recalibrate after moving (2) |
| 6. Recognition rather than recall | Visible task checkpoints, tissue explanations, shape labels/counts and demo guide | Interaction lab keeps command meanings adjacent to teach buttons; users can see sensor prerequisites | New users still need to learn the open-palm/pinch interaction (2) |
| 7. Flexibility and efficiency | Mouse/keyboard fallback, hands, optional speech, wrist and object gestures | Gaze target capture supports Space; saved templates can be reused; timing logger skips completed trials | Manual and gesture workflows require different calibration preparation, which the study protocol now excludes from timed task execution (1) |
| 8. Aesthetic and minimalist design | Existing warm neutral/coral dental workspace, collapsible controls | Additional sensing tools live in a dismissible lab panel; the main tooth activity remains central | On narrow screens the lab temporarily occupies much of the viewport; close it to inspect the specimen (2) |
| 9. Error recognition and recovery | Human-readable tracking/camera errors, no stale gesture replay | Lost object, capture timeout, unavailable tracker and failed gaze calibration have explicit retry messages | GPU/camera/OS issues still require device-level troubleshooting (2) |
| 10. Help and documentation | In-context tool explanations, START_HERE, demonstration guide, requirement map | Heatmaps have a density legend; raw gaze vs screen coordinates and 2D AR scope are explained | Physical camera and Windows verification must be completed on the target laptop (2) |

## Priority actions for a human review

1. Check the full desktop-camera demonstration, particularly object occlusion and $1 rejection of casual movement.
2. Check expression suggestions with several learners; an inferred expression is not a verified emotion.
3. Check screen-gaze targets against independent hold-out locations after calibration. Fit error is not accuracy.
4. Complete the real five-participant study and report paired results and limitations.
5. Ask evaluators to record task, screen, observed problem, severity, rationale and suggested fix. Keep disagreement between evaluators visible rather than claiming consensus from this inspection.

No independent evaluator scores or participant observations have been invented.
