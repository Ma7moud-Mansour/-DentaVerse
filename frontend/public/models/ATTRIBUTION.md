# Maxillary first molar

**Creator:** University of Dundee, School of Dentistry.

**Title:** Maxillary First Molar (Left).

**Original publication:** https://sketchfab.com/3d-models/maxillary-first-molar-e719a474ef7e4bd7abec508f85f1e984

**Creator profile:** https://sketchfab.com/DundeeDental

**License:** Creative Commons Attribution 4.0 International (CC BY 4.0).

**License terms:** https://creativecommons.org/licenses/by/4.0/

**Redistributed GLB obtained from:** https://github.com/sameralseedbth-Dental/dental-3d-models/blob/b8f428bd81a19b7041e3aad149e7dac7f38fd269/maxillary_first_molar.glb

**Local file:** `maxillary-first-molar-left.glb`.

**SHA-256:** `fa9dd4ce00a6bad08c7ff6311f1966aad91eedee81b34c31966f5225284ea7d3`.

The original creator's model page confirms CC Attribution and describes a left maxillary first molar made in ZBrush using CT data. The GLB also preserves the creator, original source URL, title and CC-BY-4.0 notice in its asset metadata.

## Changes in DentaVerse

The bundled GLB bytes are unchanged. Runtime transforms re-center and normalize the model, orient the crown upwards and mirror the left specimen for the right-side learning activity. The renderer adjusts lighting and material roughness. These changes are adaptations, not an endorsement by the University of Dundee.

The Dentin view uses a scaled, recolored surface as an illustrative envelope. The Pulp view is an original schematic chamber/canal illustration. Those views are not CT segmentations from the source model and are labelled illustrative in the interface.

Independent anatomy/faculty review of the mirrored model and internal illustrations remains pending. The model is for this educational interaction exercise, not diagnosis, treatment planning or measurement.

# Hand landmark model

**File:** `hand_landmarker.task`. Google's MediaPipe Hand Landmarker task bundle (Apache License
2.0), the same file already used server-side at `models/hand_landmarker.task` for the local
camera worker (`backend/workers/vision.py`). Copied here unchanged so the browser-camera bridge
(`frontend/src/BrowserCamera.jsx`, via `@mediapipe/tasks-vision`) can load it from this app's own
domain instead of a third-party CDN.
