# FDI 36 integration review

Base 8a55d68 on main. Local review branch codex/dental-assets. Only fdi_36 changed anatomy. The previous left maxillary first molar proxy remains in place for its other uses. FDI 46 still uses its earlier proxy. This avoids implying that a reflected lower left specimen has been independently validated on the right.

## Source and geometry

The Desktop DentaVerse-Assets folder contains the original package and archive, Phase_2 and its archive, Phase_2_1, plus tooling and research references. All three authored generations describe the same permanent mandibular left first molar. The six letter-coded comparison files under tools are research inputs. No other release-ready FDI tooth was found.

The final source folder retains the Blender master, high-poly arrays, simulation data, landmarks, canal paths, sculpt, interface, cusp correction and export scripts. The final cusp refinements are in the Phase_2_1 exports. Metadata still says 0.2.0. Use the folder and [exact file hash](../../frontend/public/models/ATTRIBUTION.md) to distinguish the revision. Phase 2 refines the tissue interfaces, canal profiles and materials. The apex script applies local asymmetric curvature adjustments at MB, DB, D, ML and DL while guarding tissue interfaces. The supplied geometry audit reports consistent winding and no open shells, zero-area, duplicate or self-intersecting faces in each LOD1 tissue. Those are source checks. They cannot validate clinical anatomy.

[Full inventory of GLB sizes, vertex and triangle counts and embedded texture dimensions](inventory.md). Vertices are indexed accessor counts including seam splits. The cervical center is the nominal origin. Source millimeters convert to glTF meters as (x,z,-y)/1000. +X points mesially, +Y toward the crown and +Z buccally. LOD1 bounds span 11.10 × 10.58 × 21.44 mm (mesiodistal, buccolingual, height). No left-right reflection was added. The full model is centered before switching layers, then normalized to height 3 in the workbench and 1 in AR before zoom and marker scaling. The web workbench has a slight default oblique view. The preview images are illustrative scale.

DentaVerse → Tooth_36 → Anatomy contains enamel, dentin, cementum and pulp. The sibling Landmarks group retains five cusps, CEJ, furcation and three foramina. The two roots and three canals are authored. This is an educational reconstruction pending dental review. Existing Dundee illustrations and attribution stay separate. Enamel and cementum together form the exterior. The existing tissue buttons isolate enamel, dentin or pulp, with no new cementum-only lesson. Only visible meshes participate in raycasts and BVH contact. A bounds check rejects false inside readings at thin shell rims. Signed distance near interfaces remains a local approximation.

## Geometry retention

For each master vertex, a three-mesh-bvh query measured the closest point on the corresponding LOD1 tissue in the original coordinate frame. All 260,984 exported vertices were included, including seam splits. This one-way vertex sample does not bound continuous surface error, establish clinical tolerances or validate canal patency.

| Tissue | Master vertices | p95 distance mm | Maximum mm |
|---|---:|---:|---:|
| Enamel | 63,193 | 0.00521 | 0.04170 |
| Dentin | 92,260 | 0.00447 | 0.01016 |
| Cementum | 68,927 | 0.00461 | 0.00983 |
| Pulp | 36,604 | 0.00398 | 0.00875 |

Peak enamel height within 0.7 mm of each cusp landmark, in mm relative to the cervical origin, in MB, DB, D, ML, DL order

- Master 7.120, 6.867, 6.402, 7.500, 7.241
- Runtime 7.119, 6.865, 6.397, 7.498, 7.240

The regression test checks the five heights and all tissue node names. The source retains the finer master for closer review of fissures and internal anatomy.

## Runtime decision

Use the supplied optimized LOD1 without another simplification pass. It retains landmark nodes, vertex attributes, four PBR materials and three shared 512² albedo, normal and packed occlusion/roughness/metalness maps. The 471,472-triangle master stays outside runtime. LOD1 stores 52,270 triangles and draws 23,320 in two calls on the exterior, versus 57,008 in one call for the proxy. Individual layers draw once. The 3,683,412-byte file is 18.4% smaller than the proxy and 84% smaller than the master. Lower LODs have less detail and LOD3 omits internal tissues. The compressed variant needs decoder support. The measured frame rate left no demonstrable reason for dynamic switching or a separate approximate collision proxy.

## Measured on this laptop

Edge with ANGLE D3D11 on the NVIDIA GeForce RTX 3050 Ti Laptop GPU. Run node tools/bench36.mjs from frontend. A loopback Vite page rotates the GLBs in a 900 × 650 antialiased Three.js canvas. Order was old, new, new, old. Each pass warms 30 frames and measures 180 animation intervals. Load measures local GLTFLoader fetch and parse with distinct query strings, before normalization, BVH and first render. OS caches can affect results. The first old load took 338 ms and the second 167 ms.

| Workload | Mean FPS | Mean ms | p95 ms | Load ms | CPU % | GPU % | RAM MiB | VRAM MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Proxy | 59.96 | 16.68 | 16.8 | 252.5 | 22.6 | 16.5 | 24414 | 407 |
| FDI 36 | 59.96 | 16.68 | 16.8 | 44.3 | 13.1 | 23.0 | 24067 | 253 |
| Proxy with webcam inference | 59.96 | 16.68 | 16.8 | 234.3 | 73.2 | 16.5 | 24852 | 410 |
| FDI 36 with webcam inference | 59.96 | 16.68 | 16.9 | 61.6 | 82.7 | 19.5 | 24558 | 253 |

[Recorded passes and samples](measurements.json) include the four passes per workload. CPU and used RAM reflect the whole machine via psutil. NVIDIA utilization and memory reflect the entire GPU via nvidia-smi. Means use the last three roughly one-second samples in each pass. Other applications, inference and startup vary. The resource differences cannot be attributed solely to the mesh. The benchmark measures display cadence near the refresh cap, not GPU execution time or guaranteed sustained performance.

The combined run processed 243 real webcam frames in 18.03 s through MediaPipe Hands, HandTracker and YOLOv8n with ByteTrack. 171 frames had hands and zero returned an eligible non-person track. Rendering and inference run independently. This checks concurrent load only. Complete gesture classification, the full desktop vision stack, mirror rendering and the web UI were not running together in that measurement. No live camera images are included.

## Visual checks

| Web surface | Isolated enamel |
|---|---|
| ![Surface](36-Surface.png) | ![Enamel](36-Enamel.png) |
| **Dentin** | **Pulp** |
| ![Dentin](36-Dentin.png) | ![Pulp](36-Pulp.png) |
| **Explorer contact** | **Mirror** |
| ![Explorer](36-explorer.png) | ![Mirror](36-mirror.png) |

These are stage screenshots. None uses the laptop camera as the image source.

## Rollback

Close the web demo. Switch back to main using git switch main. The base of this review was 8a55d68. The original proxy and all original files remain available. Rebuild the web app with npm --prefix frontend run build. No database migration is required.

## Verification

- Backend pytest 310 passed with 15 warnings. UI components 7 passed. Production build succeeded with the existing large chunk warning.
- Chromium first completed 26/26 before further tightening the interaction test. The last suite run passed 25 and timed out in the added test using an earlier reset selector. The corrected test then passed separately in 19.5 s. It searches 36, resets the view, checks all four lesson states, moves the explorer with acknowledged keyboard steps, confirms surface contact, places the mirror and switches back to 16. The existing mirror pixel check uses a test shape. Contact on FDI 36 is visual feedback, not a validated force or depth measurement.
- Browser AR used a synthetic JPEG, object command and track loss/recovery. Other browser tests covered hand signals, voice, gaze, quiz, privacy, session flow and navigation. The local camera tests above are separate. The original quiz and warning heuristics remain general activities and do not grade the specific anatomy of 36.

## File manifest

All tracked additions and modifications relative to 8a55d68 are listed below.

- [PROGRESS.md](../../PROGRESS.md)
- [backend/app.py](../../backend/app.py)
- [backend/context.py](../../backend/context.py)
- [backend/specimens.py](../../backend/specimens.py)
- [docs/fdi36/36-Dentin.png](../../docs/fdi36/36-Dentin.png)
- [docs/fdi36/36-Enamel.png](../../docs/fdi36/36-Enamel.png)
- [docs/fdi36/36-Pulp.png](../../docs/fdi36/36-Pulp.png)
- [docs/fdi36/36-Surface.png](../../docs/fdi36/36-Surface.png)
- [docs/fdi36/36-explorer.png](../../docs/fdi36/36-explorer.png)
- [docs/fdi36/36-mirror.png](../../docs/fdi36/36-mirror.png)
- [docs/fdi36/README.md](../../docs/fdi36/README.md)
- [docs/fdi36/inventory.md](../../docs/fdi36/inventory.md)
- [docs/fdi36/measurements.json](../../docs/fdi36/measurements.json)
- [frontend/e2e/release.spec.js](../../frontend/e2e/release.spec.js)
- [frontend/e2e/tooth36.spec.js](../../frontend/e2e/tooth36.spec.js)
- [frontend/public/models/ATTRIBUTION.md](../../frontend/public/models/ATTRIBUTION.md)
- [frontend/public/models/specimens/Tooth_36.glb](../../frontend/public/models/specimens/Tooth_36.glb)
- [frontend/src/ARView.jsx](../../frontend/src/ARView.jsx)
- [frontend/src/App.jsx](../../frontend/src/App.jsx)
- [frontend/src/Specimen.jsx](../../frontend/src/Specimen.jsx)
- [frontend/src/instruments.js](../../frontend/src/instruments.js)
- [frontend/src/tissues.js](../../frontend/src/tissues.js)
- [frontend/tools/bench36.mjs](../../frontend/tools/bench36.mjs)
- [tests/test_molar36.py](../../tests/test_molar36.py)
