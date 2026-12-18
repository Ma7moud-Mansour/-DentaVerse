"""Download the MediaPipe Face Landmarker (with blendshapes) used for facial expression monitoring.

Only nine expression scores (0–1) leave the vision worker; no face image is stored or sent.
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
        with urllib.request.urlopen(URL, timeout=120) as response, temporary.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        if temporary.stat().st_size < 1_000_000:
            temporary.unlink()
            raise SystemExit("Downloaded file is unexpectedly small; model was not installed")
        temporary.replace(destination)
    print(f"Model ready: {destination}")
    print(f"SHA256: {hashlib.sha256(destination.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
