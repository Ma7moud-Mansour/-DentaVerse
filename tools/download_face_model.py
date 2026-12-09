"""Download the versioned MediaPipe BlazeFace short-range model from Google's model host.

Face detection supplies the context signals (presence, number of people and viewing
distance). Only counts and box sizes leave the vision worker; no face image is stored.
"""
import hashlib
import urllib.request
from pathlib import Path

URL = "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT / "models" / "blaze_face_short_range.tflite"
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
