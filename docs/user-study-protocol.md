# User study protocol (Phase IV P4-09)

This is the only Phase IV rubric item that cannot be completed by code: it requires 5 real
people to actually use the app. Everything else is ready; this document plus
`tools/run_user_study.py` is the real-data counterpart to the synthetic placeholder in
`tools/experiment_timing.py`. Follow it once, with 5 willing participants (classmates, friends,
family -- anyone unfamiliar with the app works best), and the rubric item is genuinely done.

## Before you start

1. Start the backend: `.venv/Scripts/python.exe -m backend.app` (or however the team normally
   runs it).
2. Build/serve the frontend and open it in a browser on the same machine as the webcam.
3. Have a second terminal open with `tools/run_user_study.py` ready to run -- you (the
   facilitator) operate the stopwatch, not the participant.
4. Each participant does 2 trials. Each trial has both conditions (object manipulation via
   mouse/touch, and MediaPipe hand-gesture control), in alternating order across trials so order
   effects cancel out (the script handles this automatically).

## What to say to each participant (read or paraphrase)

> "Thanks for helping test a dental-anatomy learning app for a university HCI project. I'll ask
> you to do the same short task twice -- once using the mouse, once using hand gestures in front
> of the camera. I'm only timing how long the task takes; I'm not recording video or audio, and
> you can stop at any point with no consequence. Any questions before we start?"

Get a verbal yes before continuing. No written consent form is required for an ungraded,
non-identifying class exercise like this, but say clearly that nothing about their face or
identity is being recorded or kept -- this app's Face ID/gaze features must stay off during the
study (skip identification, use the guest profile) so the only thing logged is a timestamp.

## The task (identical for both conditions)

1. Select tooth 16 (already selected by default).
2. Isolate it.
3. Rotate the specimen a little to see the surface.
4. Pick the mirror tool.
5. Move it onto the tooth and place it.

For the **object** condition: have the participant do steps 1-5 with mouse/touch controls.
For the **mediapipe** condition: switch to gesture mode, complete the same calibration flow the
app already requires, then have the participant do steps 1-5 with hand gestures.

## Running the stopwatch

```powershell
.venv/Scripts/python.exe tools/run_user_study.py
```

It prompts for a participant id, then walks through trial 1 and 2, each asking you to press
Enter when the participant is ready at the start screen and again the instant they place the
tool. It writes to `data/user_study.csv` (same columns `tools/experiment_timing.py` uses:
`user, trial, condition, seconds`) -- a separate file from the synthetic one, so the two are
never confused.

## After 5 participants

```powershell
.venv/Scripts/python.exe tools/analyze_experiment.py --csv data/user_study.csv
```

This runs the identical one-way ANOVA `tools/analyze_experiment.py` already runs on the
synthetic placeholder, but now on real human timing data. Paste its console output (means,
F-statistic, p-value) into the Phase IV submission as the P4-10 write-up's real evidence, and
note in `IMPLEMENTATION_PLAN.md` that P4-09 is now backed by real participants, with the date and
`data/user_study.csv`'s row count.

`data/user_study.csv` is not committed to git (see `.gitignore`'s `data/*.db`-style rules --
add it there too if it doesn't match an existing pattern), since it may contain participants'
chosen ids; keep a copy for the submission but don't push it to a shared repository without
checking with the team first.
