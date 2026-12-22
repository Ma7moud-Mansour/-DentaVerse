# Real five-participant timing study

The user requested the complete software while leaving participant testing for later. Do not substitute generated timings for five people. Follow your course/institution's consent and study requirements.

## Design

Five participants, two input conditions, two timed repetitions per condition. The same people perform both conditions: **mouse/touch** (`object`, a legacy CSV label meaning direct on-screen object manipulation) and **MediaPipe live hand controls** (`mediapipe`). The first condition alternates across participants and reverses on the second repetition. Counterbalancing reduces systematic order bias; it does not eliminate all learning effects.

Each trial: select tooth 16, isolate it, rotate it, choose the mirror and position/place it. Give practice beforehand. Finish hand calibration and mode selection **before** starting the timer so one condition is not penalized by setup. Begin each trial from the same unisolated tooth selection; do not leave a previous completion/checkpoint as the starting state.

The “object” condition here is mouse manipulation, **not physical YOLO-prop gestures**. If the instructor wants a YOLO-versus-skeleton study, define a new matched task and condition labels before collecting data; do not relabel existing measurements.

## Procedure

1. Start the app in guest mode. Start the desktop camera for hand control. Do not enroll study participants in Face ID; do not use an existing identified profile during anonymous timing. Gaze CSV logging is disabled for guest mode; do not save face signatures, video or audio.
2. Explain the task, what is measured, where the anonymous timing file is stored, and that the participant may stop. Obtain consent under the course/institution procedure.
3. Run `.venv\Scripts\python.exe tools/run_user_study.py` in another terminal. Use P1–P5, not names. The logger asks for consent confirmation and can resume incomplete participant records without overwriting completed trials.
4. Prepare the correct input mode/calibration and reset the task before each trial. Press Enter when the person starts the task, then again at successful mirror placement. Record protocol deviations/failures separately; do not quietly replace slow or failed attempts with invented times.
5. The logger writes `data/user_study.csv` with `user,trial,condition,seconds`. Keep this file private and back it up according to the course procedure.

## Analysis and write-up

Run `.venv\Scripts\python.exe tools/analyze_experiment.py` after the five complete records exist. It verifies data structure/balance, averages the two repetitions within each participant/condition, and runs **two-condition repeated-measures ANOVA** (equivalent to paired t squared). F has degrees of freedom (1, 4) for five complete participants. The sample size is five, not twenty observations treated as independent people.

Open `data/exports/experiment_report.html`. It includes descriptive statistics, per-participant charts, F/df/p, partial eta squared, a paired mean-difference 95% confidence interval, assumptions and limitations. Print to PDF if required. Confirm the source data is genuinely measured; the script cannot authenticate collection provenance.

Write the actual task/design, equipment, condition order, exclusions/failures, participant count and results. With a small convenience sample, do not generalize to all users or claim clinical validation. The synthetic `--example` output is a software demonstration only and must never be submitted as human findings.
