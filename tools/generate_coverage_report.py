"""Generate a printable evidence checklist without inventing grades or participant results."""
from html import escape
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    lines=(ROOT/'docs/REQUIREMENTS_COVERAGE.md').read_text(encoding='utf-8').splitlines()
    body=[];table=False
    for line in lines:
        if line.startswith('|'):
            if set(line.replace('|','').replace('-','').replace(' ','')) <= {':'}:
                continue
            if not table:body.append('<table>');table=True
            cells=line.strip('|').split('|')
            body.append('<tr>'+''.join('<td>'+escape(x.strip())+'</td>' for x in cells)+'</tr>')
        else:
            if table:body.append('</table>');table=False
            if line.startswith('# '):body.append('<h1>'+escape(line[2:])+'</h1>')
            elif line.startswith('## '):body.append('<h2>'+escape(line[3:])+'</h2>')
            elif line:body.append('<p>'+escape(line)+'</p>')
    if table:body.append('</table>')
    out=ROOT/'deliverables/requirements-review.html';out.parent.mkdir(exist_ok=True)
    out.write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>DentaVerse requirements review</title><style>body{font:14px/1.7 system-ui;color:#233a35;background:#f5f3ec;margin:40px auto;max-width:1100px;padding:24px}h1{font:42px Georgia}table{border-collapse:collapse;background:white}td{padding:14px;border:1px solid #cdd6cb;vertical-align:top}tr:first-child{font-weight:bold;background:#e7eee7}@media print{body{margin:0;padding:0;background:white}tr{break-inside:avoid}}</style><button onclick="print()">Print / Save as PDF</button>'+''.join(body)+'</html>',encoding='utf-8')
    print(out)


if __name__=='__main__':main()
