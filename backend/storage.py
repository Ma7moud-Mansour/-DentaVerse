import hashlib
import json
import re
import sqlite3
from pathlib import Path

PROFILES = {
    "guest": {"id": "guest", "name": "Guest workspace", "level": "beginner"},
    "DV-STUDENT-01": {"id": "DV-STUDENT-01", "name": "Beginning learner", "level": "beginner"},
    "DV-STUDENT-02": {"id": "DV-STUDENT-02", "name": "Experienced learner", "level": "experienced"},
    "DV-TEACHER-01": {"id": "DV-TEACHER-01", "name": "Teaching demonstrator", "level": "demonstrator"},
}
LEVELS = ("beginner", "experienced", "demonstrator")
ADDRESS = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
UNSAFE = re.compile(r"[\x00-\x1f\x7f<>]")


def user_id_for(address: str) -> str:
    """The UserID captured over Bluetooth: a stable, non-reversible tag of the device address."""
    return "DV-" + hashlib.sha256(address.encode("ascii")).hexdigest()[:6].upper()


def clean_person_name(value) -> str:
    if not isinstance(value, str):
        raise ValueError("Enter the learner's name")
    name = re.sub(r"\s+", " ", UNSAFE.sub("", value)).strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("Use a name of 1–40 characters")
    return name


class Store:
    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY, user_id TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            note TEXT NOT NULL, data TEXT NOT NULL)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")
        self.db.execute("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, level TEXT NOT NULL, device TEXT NOT NULL UNIQUE,
            device_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS quiz_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL,
            seconds REAL NOT NULL, level TEXT NOT NULL, taken_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS faces (
            profile_id TEXT PRIMARY KEY, signature TEXT NOT NULL, enrolled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self.db.commit()
        self.gaze_log_path = (Path(path).parent / "gaze_log.csv") if str(path) != ":memory:" else None

    def users(self) -> list[dict]:
        rows = self.db.execute("SELECT id,name,level,device,device_name FROM users ORDER BY created_at, id")
        return [dict(row) for row in rows]

    def link_device(self, address: str, device_name: str, name: str, level: str) -> dict:
        if not isinstance(address, str) or not ADDRESS.match(address):
            raise ValueError("Invalid Bluetooth address")
        if level not in LEVELS:
            raise ValueError("Choose beginner, experienced or demonstrator")
        user = {"id": user_id_for(address), "name": clean_person_name(name), "level": level, "device": address,
                "device_name": UNSAFE.sub("", str(device_name or ""))[:60]}
        self.db.execute("""INSERT INTO users(id,name,level,device,device_name) VALUES(:id,:name,:level,:device,:device_name)
            ON CONFLICT(device) DO UPDATE SET name=excluded.name, level=excluded.level, device_name=excluded.device_name""", user)
        self.db.commit()
        return user

    def unlink(self, user_id: str) -> None:
        if self.db.execute("DELETE FROM users WHERE id=?", (user_id,)).rowcount != 1:
            raise ValueError("That learner is not linked")
        self.db.commit()

    def save_quiz(self, user_id: str, score: int, total: int, seconds: float, level: str) -> None:
        self.db.execute("INSERT INTO quiz_results(user_id,score,total,seconds,level) VALUES(?,?,?,?,?)",
                        (user_id, score, total, round(seconds, 1), level))
        self.db.commit()

    def leaderboard(self, limit: int = 8) -> list[dict]:
        """Best result per learner: most correct answers first, then the fastest time."""
        rows = self.db.execute("""SELECT user_id, score, total, seconds, taken_at FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY score*1.0/total DESC, seconds ASC, id ASC) AS rank
                FROM quiz_results) WHERE rank = 1
            ORDER BY score*1.0/total DESC, seconds ASC LIMIT ?""", (limit,))
        return [dict(row) for row in rows]

    def save(self, session: dict, user_id: str, note: str) -> None:
        existing = self.db.execute("SELECT user_id FROM sessions WHERE id=?", (session["id"],)).fetchone()
        if existing and existing["user_id"] != user_id:
            raise ValueError("Session ownership mismatch")
        self.db.execute("""INSERT INTO sessions(id,user_id,note,data) VALUES(?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET note=excluded.note,data=excluded.data,saved_at=CURRENT_TIMESTAMP""",
            (session["id"], user_id, note, json.dumps(session, allow_nan=False)))
        self.db.commit()

    def journal(self, user_id: str) -> list[dict]:
        rows = self.db.execute("SELECT id,saved_at,note,data FROM sessions WHERE user_id=? ORDER BY saved_at DESC,id DESC LIMIT 100", (user_id,))
        return [{**dict(row), "data": json.loads(row["data"])} for row in rows]

    def save_face(self, profile_id: str, signature: list[float]) -> None:
        self.db.execute("""INSERT INTO faces(profile_id,signature) VALUES(?,?)
            ON CONFLICT(profile_id) DO UPDATE SET signature=excluded.signature,enrolled_at=CURRENT_TIMESTAMP""",
            (profile_id, json.dumps(signature)))
        self.db.commit()

    def load_faces(self) -> dict[str, list[float]]:
        rows = self.db.execute("SELECT profile_id, signature FROM faces")
        return {row["profile_id"]: json.loads(row["signature"]) for row in rows}

    def forget_face(self, profile_id: str) -> None:
        self.db.execute("DELETE FROM faces WHERE profile_id=?", (profile_id,))
        self.db.commit()

    def log_gaze(self, profile_id: str, x: float, y: float, timestamp: float) -> None:
        """Append one gaze sample to a plain CSV so a reviewer can replay a session without SQLite."""
        if self.gaze_log_path is None:
            return
        is_new = not self.gaze_log_path.exists()
        with self.gaze_log_path.open("a", newline="", encoding="utf-8") as handle:
            if is_new:
                handle.write("timestamp,profile_id,x,y\n")
            handle.write(f"{timestamp:.3f},{profile_id},{x:.4f},{y:.4f}\n")

    def close(self):
        self.db.close()

    def save_workspace(self, profile_id: str, session: dict, hand: str = "right") -> None:
        # Only resumable learning state is stored. Never persist camera landmarks,
        # worker connections, calibration or Bluetooth discovery results.
        data = json.dumps({"version": 1, "profile_id": profile_id, "session": session, "hand": hand}, allow_nan=False)
        self.db.execute("INSERT INTO workspace(id,data) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (data,))
        self.db.commit()

    def load_workspace(self) -> dict | None:
        row = self.db.execute("SELECT data FROM workspace WHERE id=1").fetchone()
        if row is None:
            return None
        try:
            data = json.loads(row["data"])
            return data if isinstance(data, dict) else None
        except (ValueError, TypeError):
            return None
