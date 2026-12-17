# Face identification (Phase IV: capture user ID)

The camera can now identify the learner, as an alternative to the phone. A learner enrols their face once;
afterwards looking at the camera signs them in with their own UserID, level, journal and quiz results.

## How it works

| Step | Where | What happens |
|---|---|---|
| Detect | `backend/workers/vision.py` → `backend/faceid.py` `FaceEmbedder` | OpenCV **YuNet** finds faces and five landmarks (eyes, nose, mouth corners) about 2.5 times a second |
| Embed | same | With exactly one face in view, the face is aligned on those landmarks and **SFace** turns it into 128 numbers (L2-normalised) |
| Send | TCP `FACE_SEEN {count, embedding}` | Only the count and the 128 numbers leave the worker. No image of the face is sent or stored |
| Enrol | `backend/engine.py` `_enroll_sample` | Five samples, at least 0.4 s apart, are averaged. A sample far from the others (someone else stepped in) restarts enrolment. A face that already signs in as another learner is refused |
| Store | `backend/storage.py` table `faces` | One averaged embedding per learner. Learners can be face-only (UserID `DV-Fxxxxx`, no phone) or phone + face |
| Match | `backend/faceid.py` `best_match` | Cosine similarity against every enrolled face: accepted at ≥ 0.42 (SFace's published operating point is 0.363) and at least 0.06 above the runner-up |
| Sign in | `backend/engine.py` `_face_sign_in` | Three matching observations in a row sign the learner in (`identity_source: "face"`) with the welcome screen |

## Rules

- Two or more faces in view: no embedding is computed and nobody signs in (presentation mode still works).
- Whoever is signed in stays signed in: another recognised face (or a phone) never switches the workspace. The panel says
  "Recognised Eyad, but Borham is signed in · sign out first to switch". Signing in happens only when nobody is signed in.
- Signing out: the same face signs in again only after it has left the camera for 3 seconds.
- With the phone gate on, the sign-in screen offers **Or sign in with your face**; registration works hands-only with the on-screen keyboard.
- **Forget face** (Session setup / Preferences) deletes the stored signature; unlinking a learner deletes it too.

## Setup

```powershell
.venv\Scripts\python.exe tools/download_face_id_models.py
```

`tools/setup.ps1 -WithVision` and `DentaVerse.bat` download both models (OpenCV Zoo, Apache 2.0):
`face_detection_yunet_2023mar.onnx` and `face_recognition_sface_2021dec.onnx`. Without them the camera works as before and
the face panel says the models are missing.

## Verification

- `tests/test_faceid.py` (14 tests): matching, validation, enrolment, sign-in after confirmations, strangers and crowds
  rejected, no switching while someone is signed in, phone priority, duplicate faces refused, forget/unlink, quiet broadcasts, Phase III database migration, and the
  real YuNet/SFace models initialising on a blank frame. Embeddings in these tests are **synthetic**.
- Live check on the development laptop: the camera worker loaded both models and reported one face in view with an
  embedding to the coordinator (panel: "Face found · nobody has enrolled a face yet").
- Still to do with people: enrol and sign in real learners, and record true/false accept rates across several users and
  lighting conditions. Synthetic test vectors are not recognition-accuracy evidence.
