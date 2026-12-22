# Public pretrained weights

The original download scripts under `tools/download_*model*.py` record the source URLs. `manifest.json` records exact bytes and SHA-256 checksums. Weights are excluded from Git. Run tools/setup.ps1 -WithVision for local downloads. Python packages still require first-run installation.

- Pose, hand, face-detection and face-landmarker tasks: Google MediaPipe. See `docs/third-party/MediaPipe.LICENSE`.
- YuNet and SFace ONNX files: OpenCV Zoo. See `docs/third-party/OpenCV-Zoo.LICENSE`.
- YOLOv8n: Ultralytics public release. See `docs/third-party/Ultralytics.LICENSE` and Ultralytics licensing documentation before distribution in another product.
- Existing tooth assets retain the University of Dundee attribution and license in `frontend/public/models/ATTRIBUTION.md`.

These are public model weights, not enrolled face templates or human experiment records.
