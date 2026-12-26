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

# Additional specimens (tooth-type picker)

All six are real CC BY 4.0 University of Dundee, School of Dentistry models, from the same
GitHub mirror (`github.com/sameralseedbth-Dental/dental-3d-models`) as the molar above. Each
file's own embedded glTF `asset.extras` carries the same author/license/source metadata
independently of this file. Orientation/mirroring for these has not been independently
re-confirmed in the same way as the original molar -- see `backend/specimens.py`.

| Local file | Sketchfab source | SHA-256 |
|---|---|---|
| `specimens/maxillary_canine.glb` | https://sketchfab.com/3d-models/maxillary-canine-bd930c9b9da14f2a9a8c9b130b0e08a2 | `ed392a07ff63737e8c4e29ce2aecd42fbba89f6e27d746ccd6c1b4c902ae5336` |
| `specimens/maxillary_first_molar_with_two_root_canals.glb` | https://sketchfab.com/3d-models/maxillary-first-molar-with-two-root-canals-9481d0b5150b44f2bfbbb53b688cdf87 | `48338382a90a31027ae00448b25a18b3f3ba713fa1cd151d8ab0a4917deb4a09` |
| `specimens/mandibular_left_canine.glb` | https://sketchfab.com/3d-models/mandibular-left-canine-1082011ab5aa46bb96b2af6a02a4ec0c | `5ea2839a41122b4fb32a12dc2fb05c0fe69c1b1ad3dfa33f8c0fa239e2742bcb` |
| `specimens/maxillary_lateral_incisor.glb` | University of Dundee, School of Dentistry (Sketchfab) | `ba580fa83a1ed4cd3ce81eba564d24ffd2c6bcf6a10e7ee457c1ebd6c42f2962` |
| `specimens/maxillary_first_premolar.glb` | University of Dundee, School of Dentistry (Sketchfab) | `9b1f6fb6808f4cd1c49568ccaa8077d28e719edcb752f9ebe256ff726ec9a583` |
| `specimens/maxillary_second_molar.glb` | University of Dundee, School of Dentistry (Sketchfab) | `708ed5ee854af6a81526202e5c7f9703a88d67bcf4593ff379beecfbae12841e` |

**License (all six):** Creative Commons Attribution 4.0 International (CC BY 4.0),
https://creativecommons.org/licenses/by/4.0/

# Jaw and scanned teeth (`jaw/`)

**Credit:** adapted from [DentVoxel v5](https://doi.org/10.6084/m9.figshare.31239889.v5) by You Zhou, Yan Xu and Mihai-Adrian Tarce, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Cite:** Zhou, Y., Xu, Y., Khalil, B. et al. A dental cone-beam computed tomography dataset with instance-level annotations of 38 anatomical structures. Scientific Data (2026). https://doi.org/10.1038/s41597-026-08868-8

**License note:** the dataset's own `dataset_DentVoxel.json` states CC BY 4.0. The licence field in the Figshare API was empty when checked. The licence does not settle separate privacy rights.

**Files:** `jaw.glb` (SHA-256 `3bfaeba68fc7b18aaee5258e072a9c3f31b38eaec141aef307c7494c5783916d`) holds 32 teeth, gums and bone. `tooth_NN.glb` are 19 of those teeth on their own. `tools/build_jaw_models.py` made them from the project's phase 3.2 `Upper.glb` (SHA-256 `5bccda43be2db5396cd01df90e2d192f1568b754f917ecb13f4ba6e56aae5453`) and phase 3.1 `Lower.glb` (SHA-256 `0204893d0380a94253717113a858fc45ed6637d425209ab1fbb09dc339ad4ef1`), which are kept outside this repository.

**Changes by DentaVerse:** surfaces extracted from the published labels of case 0034, smoothed, reduced and oriented; bone trimmed at the sockets; upper bone cropped; colours added. The gum, palate folds and gum line are modeled, not scanned. The app hides root ends that leave the modeled gum while the gum is shown.

**Limits:** one adult at 0.3 mm resolution. The gap between the arches is the scan position, not a verified bite. Dental review is pending, and the model is for education only.

# Hand landmark model

**File:** `hand_landmarker.task`. Google's MediaPipe Hand Landmarker task bundle (Apache License
2.0), the same file already used server-side at `models/hand_landmarker.task` for the local
camera worker (`backend/workers/vision.py`). Copied here unchanged so the browser-camera bridge
(`frontend/src/BrowserCamera.jsx`, via `@mediapipe/tasks-vision`) can load it from this app's own
domain instead of a third-party CDN.

## DentaVerse FDI 36

Tooth_36.glb reproduces the supplied Phase_2_1/Models/Tooth_36_LOD1.glb (SHA256 85a0b9fc2284e7a66f941d71c3394e096c3affe026199543ab5e735094f40c06). Authored for DentaVerse. No separate public licence assigned. The Dundee licence above applies only to the earlier models. The four modeled tissues are educational reconstructions pending dental review. There is no donor segmentation or vascular reconstruction. The source reports comparison against [Casper Jonker, University of Pretoria, 2024](https://doi.org/10.25403/UPresearchdata.25922332.v1) (B2 sections, CC BY 4.0). No B2 triangles or comparison panels are included.
