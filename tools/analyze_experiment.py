"""Paired, two-condition repeated-measures ANOVA and a printable research report.

Default input is REAL study data (not present until collected). Example:
 python tools/analyze_experiment.py --csv data/user_study.csv
For a labelled demonstration only:
 python tools/analyze_experiment.py --example
Each participant contributes one mean per condition; trials are not extra people.
For two conditions, repeated-measures ANOVA F equals paired t squared.
"""
import argparse
import csv
import math
import statistics
from html import escape
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    """Compatibility helper; analysis uses participant-paired rows below."""
    groups = {}
    with Path(path).open(newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            groups.setdefault(row['condition'], []).append(float(row['seconds']))
    return groups


def read_records(path):
    with Path(path).open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if not {'user','trial','condition','seconds'} <= set(reader.fieldnames or []):
            raise ValueError('CSV needs user,trial,condition,seconds columns')
        rows, seen = [], set()
        for line, row in enumerate(reader, 2):
            user, condition = row['user'].strip().upper(), row['condition'].strip()
            try:
                trial, seconds = int(row['trial']), float(row['seconds'])
            except (ValueError, TypeError):
                raise ValueError(f'Invalid trial/time on line {line}') from None
            if not user or not condition or trial < 1 or not math.isfinite(seconds) or seconds <= 0:
                raise ValueError(f'Invalid or missing measurement on line {line}')
            key = (user, trial, condition)
            if key in seen:
                raise ValueError(f'Duplicate user/trial/condition on line {line}')
            seen.add(key)
            rows.append(dict(user=user, trial=trial, condition=condition, seconds=seconds))
    if not rows:
        raise ValueError('No measurements yet. Record the real participants first.')
    return rows


def analyze(rows, minimum=5):
    conditions = sorted({r['condition'] for r in rows})
    users = sorted({r['user'] for r in rows})
    if len(conditions) != 2:
        raise ValueError('This study requires exactly two within-participant conditions')
    if len(users) < max(3, minimum):
        raise ValueError(f'Need at least {max(3,minimum)} complete participants; found {len(users)}')
    cell = {(u,c): [r for r in rows if r['user']==u and r['condition']==c] for u in users for c in conditions}
    reference = {r['trial'] for r in cell[users[0],conditions[0]]}
    if reference != {1, 2} or any({r['trial'] for r in records} != reference for records in cell.values()):
        raise ValueError('Unbalanced/missing trials: every participant needs the same trials in both conditions')
    matrix = np.array([[statistics.mean(r['seconds'] for r in cell[u,c]) for c in conditions] for u in users])
    differences = matrix[:,1]-matrix[:,0]
    variance = float(np.var(differences, ddof=1))
    if variance <= 1e-12:
        raise ValueError('No measurable variance in paired differences; ANOVA is undefined. Check the measurements.')
    n = len(users)
    t = float(differences.mean()/math.sqrt(variance/n))
    f = t*t
    p = float(stats.f.sf(f, 1, n-1))
    delta = float(differences.mean())
    half = float(stats.t.ppf(0.975,n-1)*math.sqrt(variance/n))
    normality = float(stats.shapiro(differences).pvalue) if n >= 3 else None
    return dict(users=users, conditions=conditions, means=matrix.tolist(), n=n, trials=len(reference),
                F=f, df1=1, df2=n-1, p=p, eta_partial=f/(f+n-1), difference=delta,
                ci=[delta-half,delta+half], shapiro_p=normality,
                summaries=[{'condition':c,'mean':float(matrix[:,i].mean()),'sd':float(matrix[:,i].std(ddof=1))} for i,c in enumerate(conditions)])


def report_html(result, source, synthetic, alpha=.05):
    r = result
    kind = 'SYNTHETIC EXAMPLE — NOT HUMAN RESULTS' if synthetic else 'Measured participant data — supplied CSV'
    conclusion = ('Evidence of a difference' if r['p']<alpha else 'No statistically significant difference detected')
    highest = max(max(row) for row in r['means']) or 1
    rows = ''.join(f'<tr><th>{escape(u)}</th>'+''.join(f'<td>{v:.3f}s</td>' for v in values)+'</tr>' for u,values in zip(r['users'],r['means']))
    bars = ''.join('<div class="pair"><b>'+escape(u)+'</b>'+''.join(f'<div class="bar b{i}" style="width:{max(1,90*v/highest):.2f}%">{escape(r["conditions"][i])} · {v:.2f}s</div>' for i,v in enumerate(values))+'</div>' for u,values in zip(r['users'],r['means']))
    summary = ''.join(f'<li><strong>{escape(s["condition"])}</strong>: mean {s["mean"]:.3f}s, SD {s["sd"]:.3f}s</li>' for s in r['summaries'])
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>DentaVerse experiment report</title><style>
body{{background:#f5f3ec;color:#233a35;font:15px/1.7 system-ui;margin:0}}main{{max-width:900px;margin:auto;padding:48px 32px}}h1{{font:44px Georgia;margin:12px 0}}h2{{font:26px Georgia}}.badge{{background:#233a35;color:white;padding:8px 14px;border-radius:6px;font-size:12px;letter-spacing:1px}}section{{background:white;padding:25px;margin:24px 0;border:1px solid #daddd5;border-radius:18px}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;border-bottom:1px solid #ddd;padding:12px}}.pair{{margin:18px 0}}.bar{{box-sizing:border-box;border-radius:5px;padding:6px 10px;font-size:12px;white-space:nowrap;min-width:180px;margin:4px 0;color:white}}.b0{{background:#315e4f}}.b1{{background:#b65342}}button{{background:#233a35;color:white;padding:12px;border:0;border-radius:6px}}@media print{{body{{background:white}}main{{padding:0}}button{{display:none}}section{{break-inside:avoid}}}}</style><main>
<span class="badge">DENTAVERSE / RESEARCH</span><h1>Interaction, measured.</h1><p><strong>{kind}</strong><br>Source: {escape(str(source))}</p><button onclick="window.print()">Print / Save as PDF</button>
<section><h2>Design and measurements</h2><p>{r['n']} participants · {r['trials']} trials per condition · two within-participant conditions. Completion time in seconds; lower is faster. Trials are averaged within each participant and condition before analysis.</p><ul>{summary}</ul></section>
<section><h2>Participant comparison</h2>{bars}<table><tr><th>Participant</th>{''.join('<th>'+escape(c)+'</th>' for c in r['conditions'])}</tr>{rows}</table></section>
<section><h2>Repeated-measures ANOVA</h2><p><strong>F({r['df1']}, {r['df2']}) = {r['F']:.4f}, p = {r['p']:.6g}</strong><br>Partial η² = {r['eta_partial']:.4f} · α = {alpha}</p><p>{conclusion}{' on this synthetic example only' if synthetic else ' in these supplied measurements'}.</p><p>Mean paired difference ({escape(r['conditions'][1])} − {escape(r['conditions'][0])}): {r['difference']:.3f}s; 95% confidence interval [{r['ci'][0]:.3f}, {r['ci'][1]:.3f}]s.</p></section>
<section><h2>Assumptions and limits</h2><p>Two-condition repeated-measures ANOVA is equivalent to a paired t-test (F=t²). Participants must be independent of one another; paired differences should be approximately normal. Shapiro–Wilk p = {r['shapiro_p']:.4g}. With only a few participants this check has limited power; inspect paired differences and report uncertainty. Sphericity is automatic for two conditions.</p><p>Small convenience samples, learning/order effects, camera conditions, facilitator timing and calibration can affect results. Statistical significance does not establish general usability or clinical validity. This report validates structure and calculates statistics; it cannot verify who collected an uploaded CSV.</p></section></main></html>'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=ROOT/'data/user_study.csv')
    parser.add_argument('--example', action='store_true', help='Use the explicitly synthetic demonstration CSV')
    parser.add_argument('--report', type=Path, help='Printable HTML output')
    parser.add_argument('--alpha', type=float, default=.05)
    args = parser.parse_args()
    if not 0 < args.alpha < 1:
        parser.error('alpha must be between 0 and 1')
    path = ROOT/'data/examples/synthetic_timing.csv' if args.example else args.csv
    try:
        rows = read_records(path)
        synthetic = args.example or any(r['user'].lower().startswith('synthetic') for r in rows)
        if {r['condition'] for r in rows} != {'object', 'mediapipe'}:
            raise ValueError('Expected object and mediapipe conditions')
        result = analyze(rows)
    except (ValueError, OSError) as exc:
        parser.exit(2, f'{exc}\nNo participant findings were generated. Use --example for a labelled demonstration.\n')
    report = args.report or ROOT/'data/exports'/('SYNTHETIC_EXAMPLE.html' if synthetic else 'experiment_report.html')
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(report_html(result, path.name, synthetic, args.alpha), encoding='utf-8')
    print('SYNTHETIC EXAMPLE — NOT HUMAN RESULTS' if synthetic else 'SUPPLIED MEASUREMENTS — verify collection provenance')
    print(f"Participants: {result['n']}; trials/condition: {result['trials']}")
    for s in result['summaries']: print(f"{s['condition']}: mean={s['mean']:.3f}s SD={s['sd']:.3f}s")
    print(f"Repeated-measures ANOVA: F(1,{result['df2']})={result['F']:.4f}, p={result['p']:.6g}; partial eta²={result['eta_partial']:.4f}")
    print(f'Report: {report}')


if __name__ == '__main__':
    main()
