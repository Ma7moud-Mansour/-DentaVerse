# Running the survey with Google Forms

All twelve questions live in one place: [`survey-spec.json`](survey-spec.json). The Google Form, the importer and the
report are all generated from it, so the wording and the answer codes can never drift apart.

## 1. Create the form (2 minutes)

1. Open <https://script.google.com> → **New project**.
2. Paste the whole of [`deliverables/survey/CreateDentaVerseForm.gs`](../../deliverables/survey/CreateDentaVerseForm.gs).
3. Save, pick `createDentaVerseForm` in the toolbar and press **Run**. Allow access when Google asks.
4. Open **Execution log**: it prints the share link (send it to participants) and the edit link (for you).

The form is in Arabic, asks for consent first (required), collects no e-mail address and no names, and every question
except consent can be skipped.

## 2. Collect responses

Share the link with dental students and demonstrators. Aim for 15–30 responses. Do not ask for names or student numbers.

## 3. Download and import

In the form: **Responses → ⋮ → Download responses (.csv)**. Then, from the repository root:

```powershell
.venv\Scripts\python.exe tools\import_google_form.py "$HOME\Downloads\DentaVerse.csv"
.venv\Scripts\python.exe -m tools.survey_report data\research\google-form.csv
```

The importer maps every Arabic answer back to its stable code, drops timestamps, gives each row an anonymous code
(R001, R002, …) and excludes anyone who did not consent. The report (`data/research/survey-report.html`) contains one chart
per question, computed key findings, and for each question the design decision it informs. Free-text suggestions are
counted, never printed; read them privately and code them into themes for the critical analysis.

`data/research/` is ignored by Git, so raw responses never reach GitHub.

## 4. Critical analysis

Use the report's key findings to complete [`critical-analysis.md`](critical-analysis.md): what each result means, which
design decision it supports or challenges, what was changed, and the limits of a small convenience sample.
