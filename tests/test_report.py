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


def test_leaderboard_csv_neutralizes_formula_injection():
    rows = [
        {"user_id": "=cmd|' /C calc'!A0", "name": "=HYPERLINK(\"http://evil\")", "score": 5, "total": 5, "seconds": 10.0, "taken_at": "2026-12-19 10:00:00"},
        {"user_id": "DV-111111", "name": "+1+1", "score": 4, "total": 5, "seconds": 12.0, "taken_at": "2026-12-19 10:01:00"},
        {"user_id": "DV-222222", "name": "-2+3", "score": 3, "total": 5, "seconds": 15.0, "taken_at": "2026-12-19 10:02:00"},
        {"user_id": "DV-333333", "name": "@SUM(1,2)", "score": 2, "total": 5, "seconds": 18.0, "taken_at": "2026-12-19 10:03:00"},
        {"user_id": "DV-444444", "name": "\t=1", "score": 1, "total": 5, "seconds": 20.0, "taken_at": "2026-12-19 10:04:00"},
        {"user_id": "DV-555555", "name": "\r=1", "score": 1, "total": 5, "seconds": 21.0, "taken_at": "2026-12-19 10:05:00"},
    ]

    csv_text = render_leaderboard_csv(rows)
    import csv, io

    parsed = list(csv.reader(io.StringIO(csv_text)))
    assert parsed[1][0].startswith("'=")
    assert parsed[1][1].startswith("'=")
    assert parsed[2][1] == "'+1+1"
    assert parsed[3][1] == "'-2+3"
    assert parsed[4][1] == "'@SUM(1,2)"
    assert parsed[5][1] == "'\t=1"
    assert parsed[6][1] == "'\r=1"
    # Numeric fields stay unprefixed
    assert parsed[1][2:6] == ["5", "5", "100", "10.0"]


async def test_report_endpoint_respects_audience_privacy_mode(tmp_path):
    from backend.app import create_app

    async def get(asgi_app, path: str) -> tuple[int, str]:
        status = None
        chunks = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 0),
            "server": ("127.0.0.1", 8000),
        }
        await asgi_app(scope, receive, send)
        return status, b"".join(chunks).decode("utf-8")

    app = create_app(db_path=tmp_path / "report.db", tcp_port=0)
    async with app.router.lifespan_context(app):
        user = app.state.hub.engine.store.create_learner("Salma", "beginner")
        ok_status, ok_body = await get(app, f"/api/report/{user['id']}")
        assert ok_status == 200
        assert "Salma" in ok_body

        app.state.hub.engine.state["context"]["audience"] = True
        blocked_status, _ = await get(app, f"/api/report/{user['id']}")
        assert blocked_status == 403
