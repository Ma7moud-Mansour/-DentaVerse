"""Build an HTML survey report with charts and computed findings from actual consented responses.

Usage:
  .venv/Scripts/python.exe tools/survey_report.py data/research/google-form.csv [--output data/research/survey-report.html]

Every number is computed from the supplied rows. Free-text answers are counted, never reproduced.
"""
import argparse
import base64
import io
from collections import Counter
from pathlib import Path

from tools.analyze_survey import CHOICES, MULTI, load_responses

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "role": {"student": "Dental student", "demonstrator": "Demonstrator / teacher", "other": "Other"},
    "digital_tools_frequency": {"never": "Never", "rarely": "Rarely", "sometimes": "Sometimes", "often": "Often", "very_often": "Very often"},
    "gesture_experience": {"yes": "Yes", "no": "No", "unsure": "Not sure"},
    "useful_activities": {"identify": "Identify a tooth", "rotate": "Rotate & inspect", "layers": "View tissue layers",
                          "instrument": "Virtual instrument", "progress": "Review progress", "notes": "Save notes"},
    "device": {"laptop": "Laptop", "desktop": "Desktop", "tablet": "Tablet", "other": "Other"},
    "setting": {"alone": "Studying alone", "classroom": "Classroom", "laboratory": "Laboratory", "other": "Other"},
    "barriers": {"instructions": "Unclear instructions", "camera": "Camera setup", "accidental_gestures": "Accidental gestures",
                 "small_controls": "Small controls", "visual_complexity": "Visual complexity", "discomfort": "Fatigue / discomfort",
                 "privacy": "Privacy", "other": "Other"},
    "recovery_preferences": {"explanation": "Explain what happened", "fix_steps": "Steps to fix it", "undo_reset": "Undo / reset",
                             "pause_resume": "Pause & resume", "help": "Help"},
    "persistent_information": {"number": "Tooth number", "name": "Tooth name", "tool": "Active tool", "mode": "Control mode",
                               "instructions": "Instructions", "progress": "Progress"},
}
TITLES = {
    "role": "Q1 Role", "study_year": "Q1 Study year", "digital_tools_frequency": "Q2 Use of digital / 3D tools",
    "fdi_confidence": "Q3 Confidence with FDI numbering (1–5)", "gesture_experience": "Q4 Prior gesture-control experience",
    "useful_activities": "Q5 Most useful activities", "device": "Q6 Device", "setting": "Q6 Setting",
    "barriers": "Q7 What could make it difficult", "manual_controls_importance": "Q8 Importance of mouse/keyboard alternative (1–5)",
    "recovery_preferences": "Q9 Help when an interaction fails", "persistent_information": "Q10 Must stay visible",
    "camera_comfort": "Q11 Comfort with a camera where you study (1–5)",
}
SCALES = ("fdi_confidence", "manual_controls_importance", "camera_comfort")
# Which design decision each question informs (People, Activities, Contexts, Technologies).
INFORMS = {
    "role": "People: who the content levels (beginner / experienced / demonstrator) must serve.",
    "digital_tools_frequency": "People: how much onboarding the 3D workbench needs.",
    "fdi_confidence": "People/Activities: beginner hints and the FDI questions in the quiz.",
    "gesture_experience": "People/Technologies: guided gesture onboarding and air-drawing feedback.",
    "useful_activities": "Activities: which workbench features get prominent space.",
    "device": "Technologies: laptop webcam and Bluetooth assumptions.",
    "setting": "Contexts: audience detection and presentation mode for classrooms.",
    "barriers": "Contexts/Technologies: rejection of accidental strokes, camera guidance, fatigue prompts.",
    "manual_controls_importance": "Technologies: a full mouse/keyboard path beside every gesture.",
    "recovery_preferences": "Activities: pause, resume, reset and explanatory recovery messages.",
    "persistent_information": "Activities: what the inspector and context bar keep on screen.",
    "camera_comfort": "Contexts: privacy (no recording, private notes hidden when others watch).",
}


def chart(field, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    answered = [r[field] for r in rows if r[field]]
    options = CHOICES[field]
    counts = Counter(v for values in answered for v in values)
    names = [LABELS.get(field, {}).get(o, o) for o in options]
    values = [counts[o] / len(answered) * 100 if answered else 0 for o in options]
    fig, ax = plt.subplots(figsize=(6.4, 0.42 * len(options) + 0.9), dpi=110)
    order = range(len(options)) if field in SCALES or field in {"digital_tools_frequency", "study_year"} else sorted(range(len(options)), key=lambda i: values[i])
    order = list(order)
    bars = ax.barh([names[i] for i in order], [values[i] for i in order], color="#8fb34a")
    for bar, i in zip(bars, order):
        ax.text(bar.get_width() + 1, bar.get_y() + bar.get_height() / 2, f"{counts[options[i]]} ({values[i]:.0f}%)", va="center", fontsize=8)
    ax.set_xlim(0, 115)
    ax.set_xlabel("% of respondents who answered" + (" (multi-select)" if field in MULTI else ""), fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii"), len(answered)


def share(rows, field, predicate):
    answered = [r[field] for r in rows if r[field]]
    return (sum(1 for values in answered if predicate(values)) / len(answered) * 100, len(answered)) if answered else (None, 0)


def mean(rows, field):
    values = [int(r[field][0]) for r in rows if r[field]]
    return (sum(values) / len(values), len(values)) if values else (None, 0)


def top(rows, field, n=3):
    answered = [r[field] for r in rows if r[field]]
    counts = Counter(v for values in answered for v in values)
    return [(LABELS[field][k], c / len(answered) * 100) for k, c in counts.most_common(n)] if answered else []


def findings(rows):
    lines = []
    for field, label in (("useful_activities", "Most wanted activities"), ("barriers", "Biggest expected difficulties"),
                         ("recovery_preferences", "Preferred help after a failure"), ("persistent_information", "Must stay visible")):
        items = top(rows, field)
        if items:
            lines.append(f"<b>{label}:</b> " + ", ".join(f"{name} ({pct:.0f}%)" for name, pct in items))
    for field, label in (("manual_controls_importance", "Mouse/keyboard alternative rated important (4–5)"),
                         ("camera_comfort", "Comfortable with a camera (4–5)"), ("fdi_confidence", "Confident with FDI numbering (4–5)")):
        pct, n = share(rows, field, lambda v: int(v[0]) >= 4)
        avg, _ = mean(rows, field)
        if n:
            lines.append(f"<b>{label}:</b> {pct:.0f}% of {n} (mean {avg:.2f} / 5)")
    pct, n = share(rows, "gesture_experience", lambda v: v == ["yes"])
    if n:
        lines.append(f"<b>Used gesture controls before:</b> {pct:.0f}% of {n}")
    by_group = {}
    for group in ("yes", "no", "unsure"):
        subset = [r for r in rows if r["gesture_experience"] == [group]]
        avg, n = mean(subset, "camera_comfort")
        if n:
            by_group[LABELS["gesture_experience"][group]] = (avg, n)
    if len(by_group) > 1:
        lines.append("<b>Camera comfort by gesture experience:</b> " + ", ".join(f"{k} {v[0]:.2f} (n={v[1]})" for k, v in by_group.items()))
    return lines


def build(rows):
    comments = sum(r["has_comment"] for r in rows)
    sections = []
    for field in CHOICES:
        image, answered = chart(field, rows)
        informs = INFORMS.get(field)
        sections.append(f"""<section><h3>{TITLES[field]}</h3><p class="meta">{answered} answered · {len(rows) - answered} skipped</p>
<img alt="{TITLES[field]} chart" src="data:image/png;base64,{image}">{f'<p class="informs">Informs → {informs}</p>' if informs else ''}</section>""")
    items = "".join(f"<li>{line}</li>" for line in findings(rows))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DentaVerse Survey Results</title><style>
body{{font:15px/1.55 system-ui,Segoe UI,Arial,sans-serif;margin:0;background:#f3f2ec;color:#20342e}}
main{{max-width:980px;margin:0 auto;padding:32px 16px 60px}}h1{{font-weight:600;margin:0 0 6px}}
.summary{{background:#fcfcf8;border:1px solid #dedfd5;border-radius:10px;padding:18px 22px;margin:18px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}}
section{{background:#fcfcf8;border:1px solid #dedfd5;border-radius:10px;padding:14px 16px}}
section h3{{margin:0 0 2px;font-size:15px}}img{{max-width:100%;height:auto}}.meta{{color:#737e73;font-size:12px;margin:0 0 6px}}
.informs{{font-size:12px;color:#2b4a1e;background:#eef5df;border-radius:6px;padding:6px 9px;margin:6px 0 0}}
.note{{color:#737e73;font-size:13px}}</style></head><body><main>
<h1>DentaVerse survey results</h1>
<p class="note">{len(rows)} consented anonymous responses. Self-reported preferences from a convenience sample, not measured learning outcomes.
Percentages use the number of people who answered each question; multi-select answers can add up to more than 100%.</p>
<div class="summary"><h2>Key findings</h2><ul>{items}</ul>
<p class="note">{comments} free-text suggestions were received. They are not reproduced here; they are coded into themes by hand in the critical analysis.</p></div>
<div class="grid">{''.join(sections)}</div></main></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("responses", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "research" / "survey-report.html")
    args = parser.parse_args()
    try:
        rows = load_responses(args.responses)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Cannot build the report: {exc}\n")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build(rows), encoding="utf-8")
    print(f"Saved {args.output} from {len(rows)} responses")


if __name__ == "__main__":
    main()
