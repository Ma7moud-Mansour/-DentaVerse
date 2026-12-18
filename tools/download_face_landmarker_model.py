"""Download the MediaPipe FaceLandmarker model (478-point mesh + blendshapes) from Google's host.

Needed for facial-expression (blendshape) detection, gaze estimation and the optional, additional
face-id path alongside Bluetooth. Only landmark coordinates and blendshape scores leave the vision
worker; no face image is stored, same discipline as blaze_face_short_range (download_face_model.py).
"""
import hashlib
import urllib.request
from pathlib import Path

URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT / "models" / "face_landmarker.task"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        temporary = destination.with_suffix(".download")
        with urllib.request.urlopen(URL, timeout=60) as response, temporary.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        if temporary.stat().st_size < 100_000:
            temporary.unlink()
            raise SystemExit("Downloaded file is unexpectedly small; model was not installed")
        temporary.replace(destination)
    print(f"Model ready: {destination}")
    print(f"SHA256: {hashlib.sha256(destination.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
