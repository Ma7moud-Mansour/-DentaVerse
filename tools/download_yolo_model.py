"""Download the pretrained YOLOv8n object-detection weights from Ultralytics' GitHub release assets."""
import urllib.request
from pathlib import Path

URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt"
ROOT = Path(__file__).resolve().parents[1]


def main():
    destination = ROOT / "models" / "yolov8n.pt"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        temporary = destination.with_suffix(".download")
        with urllib.request.urlopen(URL, timeout=60) as response, temporary.open("wb") as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
        if temporary.stat().st_size < 1_000_000:
            temporary.unlink()
            raise SystemExit("Downloaded file is unexpectedly small; model was not installed")
        temporary.replace(destination)
    print(f"Model ready: {destination}")


if __name__ == "__main__":
    main()
