from backend.report import render_progress_report
from backend.storage import Store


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
