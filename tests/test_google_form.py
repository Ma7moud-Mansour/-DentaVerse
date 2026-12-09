"""Synthetic Google Forms exports verify the import and report pipeline; never participant evidence."""
import csv
import json

import pytest

from tools import build_google_form_script as builder
from tools.analyze_survey import load_responses
from tools.import_google_form import SPEC, convert, split_multi, title
from tools.survey_report import build


def google_csv(path, answers):
    """Write a CSV shaped like Google Forms' export: timestamp, consent, then 'Qn. label' columns."""
    headers = ["Timestamp", SPEC["consent"]["label"]] + [title(f) for f in SPEC["fields"]]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        for answer in answers:
            row = {"Timestamp": "2026/11/28 10:00:00 AM EET", SPEC["consent"]["label"]: answer.pop("consent", "أيوه، موافق")}
            labels = {f["key"]: title(f) for f in SPEC["fields"]}
            row.update({labels[key]: value for key, value in answer.items()})
            writer.writerow(row)


def test_generated_apps_script_embeds_every_question(tmp_path, monkeypatch):
    output = tmp_path / "form.gs"
    monkeypatch.setattr(builder, "OUTPUT", output)
    builder.main()
    script = output.read_text(encoding="utf-8")
    spec = json.loads(script.split("var SPEC = ", 1)[1].split(";\n\nfunction", 1)[0])
    assert spec == SPEC and "FormApp.create" in script and "setRequired(true)" in script
    assert {f["q"] for f in spec["fields"]} == set(range(1, 13))


def test_google_export_is_mapped_back_to_stable_codes(tmp_path):
    path = tmp_path / "synthetic-google.csv"
    google_csv(path, [
        {"role": "طالب أسنان", "study_year": "3", "fdi_confidence": "4", "useful_activities": "لف وفحص الموديل, استكشاف الطبقات",
         "barriers": "إعداد الكاميرا, حركات غير مقصودة, الخصوصية", "camera_comfort": "2", "open_comment": "SYNTHETIC PRIVATE\nTEXT"},
        {"consent": ""},
        {"role": "معيد / مدرس", "manual_controls_importance": "5"},
    ])
    rows, skipped = convert([path])
    assert skipped == 1 and [r["anonymous_code"] for r in rows] == ["R001", "R002"]
    assert rows[0]["useful_activities"] == "rotate;layers" and rows[0]["barriers"] == "camera;accidental_gestures;privacy"
    assert rows[0]["role"] == "student" and rows[1]["role"] == "demonstrator" and rows[1]["fdi_confidence"] == ""
    assert "\n" not in rows[0]["open_comment"]


def test_unknown_answers_and_foreign_csvs_are_rejected(tmp_path):
    path = tmp_path / "synthetic-google.csv"
    google_csv(path, [{"role": "طبيب"}])
    with pytest.raises(ValueError, match="unknown answer"):
        convert([path])
    other = tmp_path / "other.csv"
    other.write_text("Timestamp,Name\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="consent column"):
        convert([other])
    with pytest.raises(ValueError):
        split_multi("تحديد السن, شيء آخر", ["تحديد السن"])


def test_report_has_charts_findings_and_never_echoes_free_text(tmp_path):
    source = tmp_path / "synthetic-google.csv"
    google_csv(source, [
        {"role": "طالب أسنان", "gesture_experience": "أيوه", "camera_comfort": "4", "manual_controls_importance": "5",
         "useful_activities": "تحديد السن, استكشاف الطبقات", "barriers": "إعداد الكاميرا", "open_comment": "SYNTHETIC PRIVATE TEXT"},
        {"role": "طالب أسنان", "gesture_experience": "لأ", "camera_comfort": "2", "manual_controls_importance": "4",
         "useful_activities": "استكشاف الطبقات", "barriers": "إعداد الكاميرا, الخصوصية"},
    ])
    rows, _ = convert([source])
    converted = tmp_path / "converted.csv"
    with converted.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    html = build(load_responses([converted]))
    assert html.count("data:image/png;base64,") == 13
    assert "View tissue layers (100%)" in html and "Camera setup (100%)" in html
    assert "Mouse/keyboard alternative rated important (4–5):</b> 100% of 2 (mean 4.50 / 5)" in html
    assert "Camera comfort by gesture experience" in html
    assert "SYNTHETIC PRIVATE TEXT" not in html and "1 free-text suggestions" in html
