import hashlib
import json
import re
import sqlite3
import uuid
from pathlib import Path

PROFILES = {
    "guest": {"id": "guest", "name": "Guest workspace", "level": "beginner"},
    "DV-STUDENT-01": {"id": "DV-STUDENT-01", "name": "Beginning learner", "level": "beginner"},
    "DV-STUDENT-02": {"id": "DV-STUDENT-02", "name": "Experienced learner", "level": "experienced"},
    "DV-TEACHER-01": {"id": "DV-TEACHER-01", "name": "Teaching demonstrator", "level": "demonstrator"},
    "DV-EXAMINER-01": {"id": "DV-EXAMINER-01", "name": "Examiner", "level": "experienced", "role": "examiner"},
    "DV-COORD-01": {"id": "DV-COORD-01", "name": "Course coordinator", "level": "experienced", "role": "coordinator"},
}
LEVELS = ("beginner", "experienced", "demonstrator", "examiner", "coordinator")
ADDRESS = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
UNSAFE = re.compile(r"[\x00-\x1f\x7f<>]")


def user_id_for(address: str) -> str:
    """The UserID captured over Bluetooth: a stable, non-reversible tag of the device address."""
    return "DV-" + hashlib.sha256(address.encode("ascii")).hexdigest()[:6].upper()


def face_user_id() -> str:
    """UserID for a learner who signs in with their face only (no phone linked)."""
    return "DV-F" + uuid.uuid4().hex[:5].upper()


def clean_person_name(value) -> str:
    if not isinstance(value, str):
        raise ValueError("Enter the learner's name")
    name = re.sub(r"\s+", " ", UNSAFE.sub("", value)).strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("Use a name of 1–40 characters")
    return name


class Store:
    def __init__(self, path: str | Path):
        # Photos (opt-in only, see save_enrollment_photo) live beside the database, never inside
        # it -- an in-memory store (tests) has nowhere durable to put one, so photo saving is a
        # silent no-op there rather than writing into the process's working directory.
        self.photos_dir = None if str(path) == ":memory:" else Path(path).parent / "profile_photos"
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY, user_id TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            note TEXT NOT NULL, data TEXT NOT NULL)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")
        # Each learner's own resumable workspace is kept separately (profile_id is the key), not a
        # single slot that only ever remembers whoever checkpointed most recently. An older,
        # single-row "workspace(id=1)" table predates per-user keying; local dev/demo databases are
        # ephemeral (never committed, see AGENTS.md), so it is simply replaced rather than migrated.
        if self.db.execute("PRAGMA table_info(workspace)").fetchall() and not self.db.execute(
            "SELECT 1 FROM pragma_table_info('workspace') WHERE name='profile_id'"
        ).fetchone():
            self.db.execute("DROP TABLE workspace")
        self.db.execute("""CREATE TABLE IF NOT EXISTS workspace (
            profile_id TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at REAL NOT NULL DEFAULT 0)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, level TEXT NOT NULL, device TEXT UNIQUE,
            device_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self._allow_learners_without_phone()
        self.db.execute("""CREATE TABLE IF NOT EXISTS exercises (
            id INTEGER PRIMARY KEY, tooth TEXT NOT NULL, question TEXT NOT NULL, teacher TEXT NOT NULL)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY, exercise INTEGER NOT NULL REFERENCES exercises(id),
            learner TEXT NOT NULL, answer TEXT NOT NULL, feedback TEXT, mentor TEXT,
            score INTEGER, examiner TEXT, publisher TEXT, UNIQUE(exercise, learner))""")
        # One averaged face embedding per learner (128 numbers). Never a face image.
        self.db.execute("""CREATE TABLE IF NOT EXISTS faces (
            user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, embedding TEXT NOT NULL,
            samples INTEGER NOT NULL, enrolled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS quiz_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL,
            seconds REAL NOT NULL, level TEXT NOT NULL, taken_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        # Server-graded learning pre/post test results -- kept apart from quiz_results (a timed,
        # client-reported practice score) and from the study's task-timing CSV, since task speed
        # and learning gain are different measurements.
        self.db.execute("""CREATE TABLE IF NOT EXISTS learning_test_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, phase TEXT NOT NULL CHECK(phase IN ('pre','post')),
            score INTEGER NOT NULL, total INTEGER NOT NULL, taken_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        # Editable content for a (context, layer) pair; overrides backend/context.py's built-in text when present.
        self.db.execute("""CREATE TABLE IF NOT EXISTS content_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, context TEXT NOT NULL, layer TEXT NOT NULL,
            title TEXT NOT NULL, body TEXT NOT NULL, author_id TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(context, layer))""")
        # Every create/update/delete of a content item, so instructors can see who changed what.
        self.db.execute("""CREATE TABLE IF NOT EXISTS content_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, context TEXT NOT NULL, layer TEXT NOT NULL,
            action TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, author_id TEXT NOT NULL,
            at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self.db.commit()
        self.gaze_log_path = (Path(path).parent / "gaze_log.csv") if str(path) != ":memory:" else None

    def _allow_learners_without_phone(self):
        """Databases from Phase III required a phone per learner; face-only learners have none."""
        columns = {row["name"]: row for row in self.db.execute("PRAGMA table_info(users)")}
        if not columns["device"]["notnull"]:
            return
        self.db.executescript("""BEGIN;
            CREATE TABLE users_new (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, level TEXT NOT NULL, device TEXT UNIQUE,
                device_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO users_new SELECT id,name,level,device,device_name,created_at FROM users;
            DROP TABLE users;
            ALTER TABLE users_new RENAME TO users;
            COMMIT;""")

    def users(self) -> list[dict]:
        rows = self.db.execute("""SELECT u.id,u.name,u.level,u.device,u.device_name,f.user_id IS NOT NULL AS face
            FROM users u LEFT JOIN faces f ON f.user_id=u.id ORDER BY u.created_at, u.id""")
        return [{**dict(row), "face": bool(row["face"])} for row in rows]

    def create_learner(self, name: str, level: str) -> dict:
        """A learner without a phone, identified by their face."""
        if level not in LEVELS:
            raise ValueError("Choose a valid course role")
        user = {"id": face_user_id(), "name": clean_person_name(name), "level": level}
        self.db.execute("INSERT INTO users(id,name,level,device,device_name) VALUES(:id,:name,:level,NULL,'')", user)
        self.db.commit()
        return {**user, "device": None, "device_name": "", "face": False}

    def save_face(self, user_id: str, embedding: list[float], samples: int) -> None:
        if self.db.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone() is None:
            raise ValueError("Enrol a face for a registered learner")
        self.db.execute("""INSERT INTO faces(user_id,embedding,samples) VALUES(?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET embedding=excluded.embedding, samples=excluded.samples,
            enrolled_at=CURRENT_TIMESTAMP""", (user_id, json.dumps([round(v, 6) for v in embedding]), samples))
        self.db.commit()

    def faces(self) -> dict[str, list[float]]:
        return {row["user_id"]: json.loads(row["embedding"]) for row in self.db.execute("SELECT user_id, embedding FROM faces")}

    def forget_face(self, user_id: str) -> None:
        if self.db.execute("DELETE FROM faces WHERE user_id=?", (user_id,)).rowcount != 1:
            raise ValueError("No face is enrolled for that learner")
        self.db.commit()
        self.delete_enrollment_photo(user_id)

    def _photo_path(self, user_id: str) -> Path | None:
        if self.photos_dir is None or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", user_id or ""):
            return None
        return self.photos_dir / f"{user_id}.jpg"

    def save_enrollment_photo(self, user_id: str, jpeg_bytes: bytes) -> bool:
        """One consented photo per learner, saved only after enrollment succeeds -- never a
        requirement for face sign-in, which always works from the embedding alone. Returns False
        (never raises) when there is nowhere durable to save it, e.g. an in-memory test store."""
        path = self._photo_path(user_id)
        if path is None:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(jpeg_bytes)
        return True

    def has_enrollment_photo(self, user_id: str) -> bool:
        path = self._photo_path(user_id)
        return path is not None and path.is_file()

    def delete_enrollment_photo(self, user_id: str) -> None:
        path = self._photo_path(user_id)
        if path is not None and path.is_file():
            path.unlink()

    def link_device(self, address: str, device_name: str, name: str, level: str) -> dict:
        if not isinstance(address, str) or not ADDRESS.match(address):
            raise ValueError("Invalid Bluetooth address")
        if level not in LEVELS:
            raise ValueError("Choose a valid course role")
        user = {"id": user_id_for(address), "name": clean_person_name(name), "level": level, "device": address,
                "device_name": UNSAFE.sub("", str(device_name or ""))[:60]}
        self.db.execute("""INSERT INTO users(id,name,level,device,device_name) VALUES(:id,:name,:level,:device,:device_name)
            ON CONFLICT(device) DO UPDATE SET name=excluded.name, level=excluded.level, device_name=excluded.device_name""", user)
        self.db.commit()
        return user

    def unlink(self, user_id: str) -> None:
        self.db.execute("DELETE FROM faces WHERE user_id=?", (user_id,))
        if self.db.execute("DELETE FROM users WHERE id=?", (user_id,)).rowcount != 1:
            raise ValueError("That learner is not linked")
        self.db.commit()

    def save_quiz(self, user_id: str, score: int, total: int, seconds: float, level: str) -> None:
        self.db.execute("INSERT INTO quiz_results(user_id,score,total,seconds,level) VALUES(?,?,?,?,?)",
                        (user_id, score, total, round(seconds, 1), level))
        self.db.commit()

    def save_learning_test(self, user_id: str, phase: str, score: int, total: int) -> None:
        self.db.execute("INSERT INTO learning_test_results(user_id,phase,score,total) VALUES(?,?,?,?)",
                        (user_id, phase, score, total))
        self.db.commit()

    def learning_test_gain(self, user_id: str) -> dict | None:
        """This learner's most recent pre and post scores and the gain between them, or None if
        either phase is still missing."""
        rows = {r["phase"]: r for r in self.db.execute(
            """SELECT phase, score, total FROM learning_test_results WHERE user_id=? AND id IN (
                SELECT MAX(id) FROM learning_test_results WHERE user_id=? GROUP BY phase)""",
            (user_id, user_id)).fetchall()}
        if "pre" not in rows or "post" not in rows:
            return None
        return {"pre": rows["pre"]["score"], "post": rows["post"]["score"], "total": rows["pre"]["total"],
                "gain": rows["post"]["score"] - rows["pre"]["score"]}

    def quiz_history(self, user_id: str, limit: int = 50) -> list[dict]:
        """Every quiz attempt for one learner, most recent first."""
        rows = self.db.execute("""SELECT score, total, seconds, level, taken_at FROM quiz_results
            WHERE user_id = ? ORDER BY taken_at DESC, id DESC LIMIT ?""", (user_id, limit))
        return [dict(row) for row in rows]

    def user(self, user_id: str) -> dict | None:
        row = self.db.execute("SELECT id,name,level,device,device_name FROM users WHERE id=?", (user_id,)).fetchone()
        return dict(row) if row else None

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

    def log_gaze(self, profile_id: str, x: float, y: float, timestamp: float) -> None:
        """Append one gaze sample to a plain CSV so a reviewer can replay a session without SQLite."""
        if self.gaze_log_path is None:
            return
        is_new = not self.gaze_log_path.exists()
        with self.gaze_log_path.open("a", newline="", encoding="utf-8") as handle:
            if is_new:
                handle.write("timestamp,profile_id,x,y\n")
            handle.write(f"{timestamp:.3f},{profile_id},{x:.4f},{y:.4f}\n")

    def content_items(self) -> list[dict]:
        rows = self.db.execute("SELECT id,context,layer,title,body,author_id,created_at,updated_at FROM content_items ORDER BY context,layer")
        return [dict(row) for row in rows]

    def content_for(self, context: str, layer: str) -> dict | None:
        row = self.db.execute("SELECT id,context,layer,title,body,author_id,created_at,updated_at FROM content_items WHERE context=? AND layer=?",
            (context, layer)).fetchone()
        return dict(row) if row else None

    def _log_revision(self, context: str, layer: str, action: str, title: str, body: str, author_id: str) -> None:
        self.db.execute("INSERT INTO content_revisions(context,layer,action,title,body,author_id) VALUES(?,?,?,?,?,?)",
                         (context, layer, action, title, body, author_id))

    def content_history(self, context: str, layer: str, limit: int = 50) -> list[dict]:
        rows = self.db.execute("""SELECT action,title,body,author_id,at FROM content_revisions
            WHERE context=? AND layer=? ORDER BY at DESC, id DESC LIMIT ?""", (context, layer, limit))
        return [dict(row) for row in rows]

    def create_content(self, context: str, layer: str, title: str, body: str, author_id: str) -> dict:
        action = "update" if self.content_for(context, layer) else "create"
        self.db.execute("""INSERT INTO content_items(context,layer,title,body,author_id) VALUES(?,?,?,?,?)
            ON CONFLICT(context,layer) DO UPDATE SET title=excluded.title, body=excluded.body,
                author_id=excluded.author_id, updated_at=CURRENT_TIMESTAMP""", (context, layer, title, body, author_id))
        self._log_revision(context, layer, action, title, body, author_id)
        self.db.commit()
        return self.content_for(context, layer)

    def update_content(self, item_id: int, title: str, body: str, author_id: str | None = None) -> dict | None:
        existing = self.db.execute("SELECT context,layer FROM content_items WHERE id=?", (item_id,)).fetchone()
        if existing is None:
            return None
        self.db.execute("UPDATE content_items SET title=?, body=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (title, body, item_id))
        self._log_revision(existing["context"], existing["layer"], "update", title, body, author_id or "")
        self.db.commit()
        row = self.db.execute("SELECT id,context,layer,title,body,author_id,created_at,updated_at FROM content_items WHERE id=?", (item_id,)).fetchone()
        return dict(row) if row else None

    def delete_content(self, item_id: int, author_id: str | None = None) -> None:
        row = self.db.execute("SELECT context,layer,title,body FROM content_items WHERE id=?", (item_id,)).fetchone()
        self.db.execute("DELETE FROM content_items WHERE id=?", (item_id,))
        if row is not None:
            self._log_revision(row["context"], row["layer"], "delete", row["title"], row["body"], author_id or "")
        self.db.commit()

    def close(self):
        self.db.close()

    def save_workspace(self, profile_id: str, session: dict, hand: str = "right", now: float = 0.0) -> None:
        # Only resumable learning state is stored. Never persist camera landmarks,
        # worker connections, calibration or Bluetooth discovery results. Keyed by profile_id so
        # switching learners never overwrites another learner's own saved workspace.
        data = json.dumps({"version": 1, "profile_id": profile_id, "session": session, "hand": hand}, allow_nan=False)
        self.db.execute(
            "INSERT INTO workspace(profile_id,data,updated_at) VALUES(?,?,?) "
            "ON CONFLICT(profile_id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
            (profile_id, data, now),
        )
        self.db.commit()

    def load_workspace(self, profile_id: str | None = None) -> dict | None:
        """This learner's own saved workspace, or None if they have never checkpointed one.
        With no profile_id: whichever workspace was saved most recently -- used only to restore
        the in-progress learner on a process restart, when nobody has signed in yet this run."""
        if profile_id is None:
            # rowid as a tiebreak: two checkpoints in the same test (or the same wall-clock tick)
            # can share a timestamp, and rowid still reflects which write actually happened last.
            row = self.db.execute("SELECT data FROM workspace ORDER BY updated_at DESC, rowid DESC LIMIT 1").fetchone()
        else:
            row = self.db.execute("SELECT data FROM workspace WHERE profile_id=?", (profile_id,)).fetchone()
        return self._parse_workspace_row(row)

    @staticmethod
    def _parse_workspace_row(row) -> dict | None:
        if row is None:
            return None
        try:
            data = json.loads(row["data"])
            return data if isinstance(data, dict) else None
        except (ValueError, TypeError):
            return None
