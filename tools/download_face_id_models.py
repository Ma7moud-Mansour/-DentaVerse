"""Download the OpenCV Zoo face models used for face identification.

YuNet finds a face and its five landmarks; SFace turns the aligned face into a 128-number
embedding. Only that embedding leaves the vision worker: no face image is stored or sent.
Both models come from the official OpenCV Zoo repository (Apache 2.0).
"""
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
MODELS = {
    "face_detection_yunet_2023mar.onnx": (f"{ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx", 200_000),
    "face_recognition_sface_2021dec.onnx": (f"{ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx", 30_000_000),
}


def fetch(name: str, url: str, minimum: int) -> Path:
    destination = ROOT / "models" / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        temporary = destination.with_suffix(".download")
        with urllib.request.urlopen(url, timeout=120) as response, temporary.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        if temporary.stat().st_size < minimum:
            temporary.unlink()
            raise SystemExit(f"{name}: downloaded file is unexpectedly small; model was not installed")
        temporary.replace(destination)
    return destination


def main():
    for name, (url, minimum) in MODELS.items():
        path = fetch(name, url, minimum)
        print(f"Model ready: {path}")
        print(f"SHA256: {hashlib.sha256(path.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
