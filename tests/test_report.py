from backend.report import render_leaderboard_csv, render_progress_report
from backend.storage import Store


def test_leaderboard_csv_has_a_header_and_one_row_per_learner():
    rows = [
        {"user_id": "DV-AAAAAA", "name": "Zein", "score": 5, "total": 5, "seconds": 12.3, "taken_at": "2026-12-19 10:00:00"},
        {"user_id": "DV-BBBBBB", "name": "Lina", "score": 3, "total": 5, "seconds": 40.0, "taken_at": "2026-12-19 10:05:00"},
    ]

    csv_text = render_leaderboard_csv(rows)
    lines = csv_text.strip().splitlines()

    assert lines[0] == "learner_id,name,score,total,percent,seconds,taken_at"
    assert lines[1] == "DV-AAAAAA,Zein,5,5,100,12.3,2026-12-19 10:00:00"
    assert lines[2] == "DV-BBBBBB,Lina,3,5,60,40.0,2026-12-19 10:05:00"


def test_quiz_history_and_user_lookup(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    user = store.create_learner("Rana", "beginner")
    store.save_quiz(user["id"], 4, 5, 32.4, "beginner")
    store.save_quiz(user["id"], 5, 5, 28.1, "beginner")

    history = store.quiz_history(user["id"])
    assert [a["score"] for a in history] == [5, 4]  # most recent attempt first
    assert store.user(user["id"])["name"] == "Rana"
    assert store.user("no-such-id") is None


def test_report_renders_best_score_and_escapes_notes(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    user = store.create_learner("Hana", "experienced")
    store.save_quiz(user["id"], 3, 5, 40.0, "experienced")
    store.save_quiz(user["id"], 5, 5, 20.0, "experienced")
    store.save(
        {"id": "s1", "checkpoints": ["a", "b"]},
        user["id"],
        "<b>unsafe</b> note",
    )

    html = render_progress_report(store.user(user["id"]), store.quiz_history(user["id"]), store.journal(user["id"]))

    assert "5/5 (100%)" in html
    assert "&lt;b&gt;unsafe&lt;/b&gt; note" in html and "<b>unsafe</b>" not in html
    assert "2/3 checkpoints" in html


def test_report_handles_a_learner_with_no_history(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    user = store.create_learner("New Learner", "beginner")

    html = render_progress_report(user, store.quiz_history(user["id"]), store.journal(user["id"]))

    assert "No quiz attempts yet." in html
    assert "No session reflections saved yet." in html
