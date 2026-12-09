"""Convert a Google Forms response export (CSV) into DentaVerse's anonymous survey CSV.

Usage:
  .venv/Scripts/python.exe tools/import_google_form.py "Downloads/DentaVerse responses.csv"
      [--output data/research/google-form.csv]

Answers are mapped from their Arabic labels back to the stable codes in docs/research/survey-spec.json.
Timestamps are dropped and each row receives a sequential anonymous code (R001, R002, ...).
Rows without consent are excluded and counted, never analysed.
"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "docs" / "research" / "survey-spec.json").read_text(encoding="utf-8"))
COLUMNS = ["anonymous_code", "consented"] + [f["key"] for f in SPEC["fields"]]


def title(field) -> str:
    return f"Q{field['q']}. {field['label']}"


def split_multi(value: str, labels: list[str]) -> list[str]:
    """Google Forms joins checkbox answers with ", "; match known labels greedily so commas inside labels survive."""
    remaining, chosen = value.strip(), []
    while remaining:
        match = next((label for label in sorted(labels, key=len, reverse=True) if remaining.startswith(label)), None)
        if match is None:
            raise ValueError(f"Unknown choice near: {remaining[:30]!r}")
        chosen.append(match)
        remaining = remaining[len(match):].lstrip(",").strip()
    return chosen


def convert(paths):
    rows, skipped = [], 0
    for path in paths:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            consent_header = next((h for h in headers if h.strip() == SPEC["consent"]["label"]), None)
            if consent_header is None:
                raise ValueError("This CSV does not look like the DentaVerse Google Form export (consent column missing)")
            columns = {}
            for field in SPEC["fields"]:
                header = next((h for h in headers if h.strip() == title(field)), None)
                if header is None:
                    raise ValueError(f"Missing column for {title(field)}")
                columns[field["key"]] = header
            yes = SPEC["consent"]["options"][0][1]
            for line, raw in enumerate(reader, 2):
                if not any((v or "").strip() for v in raw.values()):
                    continue
                if (raw.get(consent_header) or "").strip() != yes:
                    skipped += 1
                    continue
                row = {"anonymous_code": f"R{len(rows) + 1:03d}", "consented": "yes"}
                for field in SPEC["fields"]:
                    value = (raw.get(columns[field["key"]]) or "").strip()
                    if field["type"] == "text":
                        row[field["key"]] = value.replace("\r", " ").replace("\n", " ")
                    elif not value:
                        row[field["key"]] = ""
                    elif field["type"] == "scale":
                        if value not in {"1", "2", "3", "4", "5"}:
                            raise ValueError(f"Row {line}: {field['key']} must be 1–5")
                        row[field["key"]] = value
                    else:
                        codes = {label: code for code, label in field["options"]}
                        labels = split_multi(value, list(codes)) if field["type"] == "multi" else [value]
                        if any(label not in codes for label in labels):
                            raise ValueError(f"Row {line}: unknown answer for {field['key']}")
                        row[field["key"]] = ";".join(codes[label] for label in labels)
                rows.append(row)
    return rows, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv", nargs="+", help="Google Forms response export(s)")
    parser.add_argument("--output", default=str(ROOT / "data" / "research" / "google-form.csv"))
    args = parser.parse_args()
    rows, skipped = convert(args.csv)
    if not rows:
        raise SystemExit("No consented responses found; nothing was written")
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Imported {len(rows)} consented responses ({skipped} without consent excluded) -> {output}")


if __name__ == "__main__":
    main()
