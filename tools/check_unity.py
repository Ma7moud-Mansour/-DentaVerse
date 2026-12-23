"""Check Unity Play Mode using a disposable loopback DentaVerse session."""
import argparse
import json
from websockets.sync.client import connect
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app import create_app
from backend.protocol import Message


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("editor", type=Path)
    parser.add_argument("--project", type=Path, default=ROOT/"Unity")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    editor = args.editor.resolve(strict=True)
    log = ROOT / ".review" / "unity-check.log"
    log.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(DENTAVERSE_PHONE_GATE="0", DENTAVERSE_OBJECT_TEMPLATES=str(Path(tmp)/"templates.json"))
        app = create_app(Path(tmp)/"test.db", tcp_port=0)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8029, log_level="warning"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic()+15
            while not server.started:
                if not thread.is_alive() or time.monotonic()>deadline:
                    raise RuntimeError("Test server unavailable")
                time.sleep(.1)
            with connect("ws://127.0.0.1:8029/ws", origin="http://127.0.0.1:5174") as ws:
                session = json.loads(ws.recv(timeout=5))["state"]["session"]["id"]
                for action, payload in [("select_tooth", {"tooth": "fdi_36"}), ("isolate", {}), ("zoom", {"value": 1.25})]:
                    event = Message(source="ui", type=action, session_id=session, payload=payload)
                    ws.send(event.model_dump_json())
                    while True:
                        response = json.loads(ws.recv(timeout=5))
                        if response.get("type") == "error":
                            raise RuntimeError(response)
                        if response.get("event_id") == str(event.event_id):
                            break
            subprocess.run([str(editor), "-batchmode", *([] if args.render else ["-nographics"]), "-projectPath", str(args.project.resolve()),
                            "-executeMethod", "DentalPlayCheck.Run", "-logFile", str(log)],
                           env=dict(os.environ, DV_UNITY_CHECK="1"), timeout=420, check=True)
            if "DENTAVERSE_PLAY_OK" not in log.read_text(encoding="utf8", errors="replace"):
                raise RuntimeError("Missing Unity verification marker")
            print("Unity Play Mode received the left molar, tissues and zoom.")
        finally:
            server.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    main()
