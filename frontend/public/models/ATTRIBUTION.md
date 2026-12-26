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

# Jaw and simplified teeth (`jaw/`)

**Credit:** BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International.

**Source:** https://dbarchive.biosciencedbc.jp/en/bodyparts3d/ (`isa_BP3D_4.0_obj_99.zip`, SHA-256 `ac7d9ab0b3d75b4c75445f0f39e3782f309bbb321d2191f449773107ae504793`).

**License terms:** https://creativecommons.org/licenses/by/4.0/

`jaw.glb` (SHA-256 `8855cbaf213dc18fa28d3cad3209e4b6ea4cfef2d340aea44d7cd5a33002adda`) holds 28 permanent teeth, both gums, both maxillae and the mandible. `tooth_NN.glb` are 15 of those teeth on their own. All were made by `tools/build_jaw_models.py`.

**Changes in DentaVerse:** duplicate points merged, small loose fragments removed from teeth, holes in teeth closed, parts moved and turned, colours added. The app hides root ends that leave the gum until a tooth is lifted out.

**Limits:** 900 to 2,200 triangles per tooth. Front roots are longer than usual. Left and right are near mirror images. There are no wisdom teeth. Dental review is pending, and this is not a scan of one patient.

# Hand landmark model

**File:** `hand_landmarker.task`. Google's MediaPipe Hand Landmarker task bundle (Apache License
2.0), the same file already used server-side at `models/hand_landmarker.task` for the local
camera worker (`backend/workers/vision.py`). Copied here unchanged so the browser-camera bridge
(`frontend/src/BrowserCamera.jsx`, via `@mediapipe/tasks-vision`) can load it from this app's own
domain instead of a third-party CDN.

## DentaVerse FDI 36

Tooth_36.glb reproduces the supplied Phase_2_1/Models/Tooth_36_LOD1.glb (SHA256 85a0b9fc2284e7a66f941d71c3394e096c3affe026199543ab5e735094f40c06). Authored for DentaVerse. No separate public licence assigned. The Dundee licence above applies only to the earlier models. The four modeled tissues are educational reconstructions pending dental review. There is no donor segmentation or vascular reconstruction. The source reports comparison against [Casper Jonker, University of Pretoria, 2024](https://doi.org/10.25403/UPresearchdata.25922332.v1) (B2 sections, CC BY 4.0). No B2 triangles or comparison panels are included.
