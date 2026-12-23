"""Shared exercises on a single local coordinator. Roles come from the active profile."""
from backend.specimens import SPECIMENS

ACTIONS = {"demonstrator": "course_assign", "beginner": "course_answer",
           "experienced": "course_feedback", "examiner": "course_grade",
           "coordinator": "course_publish"}


def profile(role):
    if role in ("examiner", "coordinator"):
        return {"role": role, "level": "experienced"}
    return {"level": role}


def active_role(state):
    user = state["profile"]
    if user["id"] == "guest" or state["locked"] or state["pending_identity"]:
        return None
    if state["gate"]["enabled"] and state["identity_source"] not in ("face", "bluetooth"):
        return None
    return user.get("role", user["level"])


def view(db, state):
    role = active_role(state)
    if not role or state["session"]["screen"] != "studio":
        return None
    uid = state["profile"]["id"]
    tasks = {r["id"]: dict(r, entries=[]) for r in db.execute(
        "SELECT id,question,tooth FROM exercises ORDER BY id DESC")}
    for row in db.execute("SELECT * FROM submissions WHERE learner=? OR ? ORDER BY id",
                          (uid, role != "beginner")):
        published = row["publisher"] is not None
        entry = {"id": row["id"], "answer": row["answer"], "feedback": row["feedback"],
                 "published": published}
        if published or role in ("examiner", "coordinator"):
            entry["score"] = row["score"]
        tasks[row["exercise"]]["entries"].append(entry)
    return {"role": role, "tasks": list(tasks.values())}


def apply(db, state, action, payload):
    role = active_role(state)
    if ACTIONS.get(role) != action or state["session"]["paused"]:
        raise ValueError("This course action is unavailable for your role or session")
    uid = state["profile"]["id"]
    text = payload.get("text")
    if action in ("course_assign", "course_answer", "course_feedback"):
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 500:
            raise ValueError("Enter 1 to 500 characters")
        text = text.strip()
    key = payload.get("id")
    if action != "course_assign" and (type(key) is not int or not 0 < key < 2**63):
        raise ValueError("Invalid coursework ID")
    with db:
        if action == "course_assign":
            tooth = payload.get("tooth")
            if not isinstance(tooth, str) or tooth not in SPECIMENS:
                raise ValueError("Select a specimen")
            db.execute("INSERT INTO exercises(tooth,question,teacher) VALUES(?,?,?)", (tooth,text,uid))
            return
        if action == "course_answer":
            result = db.execute("""INSERT OR IGNORE INTO submissions(exercise,learner,answer)
                SELECT id,?,? FROM exercises WHERE id=?""", (uid,text,key))
        elif action == "course_feedback":
            result = db.execute("UPDATE submissions SET feedback=?,mentor=? WHERE id=? AND feedback IS NULL",
                                (text,uid,key))
        elif action == "course_grade":
            score = payload.get("score")
            if type(score) is not int or not 0 <= score <= 10:
                raise ValueError("Enter a whole score from 0 to 10")
            result = db.execute("""UPDATE submissions SET score=?,examiner=? WHERE id=?
                AND feedback IS NOT NULL AND score IS NULL""", (score,uid,key))
        else:
            result = db.execute("""UPDATE submissions SET publisher=? WHERE id=?
                AND score IS NOT NULL AND publisher IS NULL""", (uid,key))
        if not result.rowcount:
            raise ValueError("This step is unavailable or already complete")
