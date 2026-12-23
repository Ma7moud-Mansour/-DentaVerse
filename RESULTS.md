# DentaVerse | Results

**Software revision** [2e8bef2](https://github.com/Ma7moud-Mansour/-DentaVerse/commit/2e8bef2)

In the Web AR test, moving a tracked object in a clockwise circle advanced the specimen from Surface to Enamel. A second circle in the opposite direction advanced it to Dentin. A third circle after leaving AR kept Dentin selected. The test used simulated object coordinates and required no template recording.

## Software verification

| Check | Recorded result | Coverage |
|---|---|---|
| Backend | 348 passed, 15 warnings | Full pytest suite |
| Frontend components | 9 passed | Includes circle detection and tracking interruptions |
| Chromium | 3 passed | Targeted AR and instrument scenarios |
| Production build | Completed in 17.29 seconds | Vite reported a large bundle warning |

The [circle tests](frontend/component-tests/lab.test.jsx) accepted slow loops in either direction with repeated samples. Partial arcs, small movements, straight paths, missing targets, changed track IDs and long gaps produced no layer change. The [browser tests](frontend/e2e/release.spec.js) also verified that the existing manual teaching workflow still worked.

In a separate [coursework test](frontend/e2e/coursework.spec.js), the teacher posted a question, a student submitted an answer, a peer mentor provided feedback, an examiner assigned a score and the coordinator released it. [Server tests](tests/test_coursework.py) verified that students could not grade their own submissions, see another student's answer or see an unreleased score.

## FDI 36 model performance

The mandibular left first molar replaced a maxillary proxy at FDI 36. The earlier benchmark used Edge with WebGL on an NVIDIA GeForce RTX 3050 Ti Laptop GPU. Each model ran twice per workload at 900 × 650 pixels, with 30 warm-up frames and 180 measured frame intervals per pass.

| Metric | Previous proxy | FDI 36 |
|---|---:|---:|
| GLB size | 4.51 MB | 3.68 MB |
| Exterior triangles rendered | 57,008 | 23,320 |
| Exterior draw calls | 1 | 2 |
| Mean local load time | 252.5 ms | 44.3 ms |
| Mean load time with webcam processing | 234.3 ms | 61.6 ms |
| Mean rendering rate with webcam processing | 59.96 FPS | 59.96 FPS |
| Mean frame interval with webcam processing | 16.68 ms | 16.68 ms |

With webcam processing active, the new model loaded about **74% faster** while maintaining the same measured rendering rate. Load time covers local fetching and parsing. The benchmark excluded the first render and collision setup.

The camera pipeline processed **243 frames in 18.03 seconds**, about **13.5 frames per second**. Hands appeared in 171 processed frames. No eligible non-person object was tracked during that run. The rendering rate alone cannot establish pointer responsiveness or live circle recognition accuracy.

[Recorded measurements](docs/fdi36/measurements.json) · [Benchmark method and screenshots](docs/fdi36/README.md)

## Geometry and interaction

![FDI 36 shown in the web workbench](docs/fdi36/36-Surface.png)

The maximum sampled distance from the 260,984 master vertices to their corresponding runtime tissue surfaces was 0.042 mm. The five cusp heights differed by less than 0.006 mm. These measurements describe preservation of the authored model. Dental review remains pending.

The [instrument test](frontend/e2e/tooth36.spec.js) verified explorer contact and mirror placement. Unity Play Mode loaded all eight specimens and displayed the selected left molar at 1.25× zoom. Vuforia initialized with a real webcam and created the image target. No printed target was presented, so physical tracking stability and reacquisition remain unmeasured.

## Hand tracking under simulated interruptions

The [bimanual replay study](deliverables/bimanual-replay-result.json) covered 96 synthetic runs across 32 configurations. The affected hand held its position in all 32 omission runs. The opposite hand followed its reference trajectory exactly in all 64 comparisons.

## Remaining evaluation

Live object-circle recognition still needs trials with physical props in both directions, including ordinary movements to measure unintended activations. Participant task times, usability ratings and pre/post learning gains require verified participant data. Synthetic examples are excluded from those outcomes.
