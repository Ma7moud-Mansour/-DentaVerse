"""Render a learner's progress as a single self-contained HTML page.

An instructor or the learner can open this in any browser, or print it to PDF,
without installing anything. It is built only from what the Store already
records (quiz attempts, saved session journal entries) -- never from
simulated or assumed activity.
"""
from __future__ import annotations

import csv
import io
from html import escape


def _pct(score: int, total: int) -> int:
    return round(100 * score / total) if total else 0


def _quiz_rows(attempts: list[dict]) -> str:
    if not attempts:
        return "<tr><td colspan=\"4\" class=\"empty\">No quiz attempts yet.</td></tr>"
    rows = []
    for a in attempts:
        rows.append(
            f"<tr><td>{escape(str(a['taken_at']))}</td><td>{escape(str(a['level']))}</td>"
            f"<td>{a['score']}/{a['total']} ({_pct(a['score'], a['total'])}%)</td>"
            f"<td>{a['seconds']:.1f}s</td></tr>"
        )
    return "\n".join(rows)


def _journal_rows(entries: list[dict]) -> str:
    if not entries:
        return "<li class=\"empty\">No session reflections saved yet.</li>"
    items = []
    for e in entries:
        checkpoints = len(e.get("data", {}).get("checkpoints", []))
        note = escape(e.get("note") or "No reflection added.")
        items.append(
            f"<li><strong>{escape(str(e['saved_at']))} UTC</strong> &middot; "
            f"{checkpoints}/3 checkpoints<br><span class=\"note\">{note}</span></li>"
        )
    return "\n".join(items)


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value):
    """Neutralize spreadsheet formula injection on exported text cells."""
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return f"'{value}"
    return value


def render_leaderboard_csv(rows: list[dict]) -> str:
    """CSV of the quiz leaderboard for an instructor to open in a spreadsheet.

    `rows` are Store.leaderboard() rows, each with a 'name' key merged in by the caller.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["learner_id", "name", "score", "total", "percent", "seconds", "taken_at"])
    for row in rows:
        writer.writerow([
            _safe_csv_cell(row["user_id"]),
            _safe_csv_cell(row.get("name", "")),
            row["score"],
            row["total"],
            _pct(row["score"], row["total"]),
            row["seconds"],
            _safe_csv_cell(row["taken_at"]),
        ])
    return buffer.getvalue()


def render_progress_report(user: dict, quiz_history: list[dict], journal: list[dict]) -> str:
    """Build the report page. `user` is a Store.user()/Store.create_learner() row."""
    best = max(quiz_history, key=lambda a: (a["score"] / a["total"] if a["total"] else 0, -a["seconds"]), default=None)
    best_html = (
        f"{best['score']}/{best['total']} ({_pct(best['score'], best['total'])}%) in {best['seconds']:.1f}s"
        if best else "No attempts yet"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>DentaVerse progress report -- {escape(user['name'])}</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 760px; margin: 2rem auto; padding: 0 1rem; color: #1D302C; }}
  h1 {{ margin-bottom: 0.2rem; }}
  .sub {{ color: #737E73; margin-top: 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 1rem 0; }}
  th, td {{ text-align: left; padding: 0.4rem 0.6rem; border-bottom: 1px solid #DEDFD5; }}
  .empty {{ color: #737E73; font-style: italic; }}
  .stat {{ display: inline-block; background: #DBEEAB; border-radius: 8px; padding: 0.6rem 1rem; margin: 0.4rem 0.6rem 0.4rem 0; }}
  ul {{ list-style: none; padding: 0; }}
  li {{ padding: 0.5rem 0; border-bottom: 1px solid #DEDFD5; }}
  .note {{ color: #334; }}
  @media print {{ body {{ margin: 0; }} }}
</style>
</head>
<body>
  <h1>{escape(user['name'])}</h1>
  <p class="sub">Level: {escape(user['level'])} &middot; Learner ID: {escape(user['id'])}</p>

  <div class="stat">Quiz attempts: {len(quiz_history)}</div>
  <div class="stat">Best score: {best_html}</div>
  <div class="stat">Journal entries: {len(journal)}</div>

  <h2>Quiz history</h2>
  <table>
    <thead><tr><th>Taken (UTC)</th><th>Level</th><th>Score</th><th>Time</th></tr></thead>
    <tbody>{_quiz_rows(quiz_history)}</tbody>
  </table>

  <h2>Session journal</h2>
  <ul>{_journal_rows(journal)}</ul>
</body>
</html>"""
