import numpy as np
import pytest
from scipy.stats import ttest_rel
from tools.analyze_experiment import analyze, read_records, report_html


def test_paired_anova_matches_t_squared_without_treating_trials_as_people():
    rows=[{'user':f'P{i}','trial':t,'condition':c,'seconds':float(10+i+(i%3+1 if c=='gesture' else 0)+t/10)} for i in range(1,6) for t in (1,2) for c in ('gesture','mouse')]
    r=analyze(rows)
    matrix=np.array(r['means'])
    assert r['n']==5 and r['df2']==4 and r['trials']==2
    assert r['F']==pytest.approx(ttest_rel(matrix[:,0],matrix[:,1]).statistic**2)
    assert r['p']==pytest.approx(ttest_rel(matrix[:,0],matrix[:,1]).pvalue)
    assert 'SYNTHETIC EXAMPLE' in report_html(r,'example.csv',True)
    assert 'SYNTHETIC EXAMPLE' not in report_html(r,'real.csv',False)
    with pytest.raises(ValueError,match='Unbalanced'):
        analyze(rows[:-1])


@pytest.mark.parametrize('text',['user,trial,condition,seconds\nP1,1,mouse,nan\n','user,trial,condition,seconds\nP1,1,mouse,2\nP1,1,mouse,3\n'])
def test_anova_rejects_invalid_or_duplicate_observations(tmp_path,text):
    p=tmp_path/'study.csv';p.write_text(text)
    with pytest.raises(ValueError):read_records(p)

def test_rejects_single_trial_and_case_duplicates(tmp_path):
    with pytest.raises(ValueError, match='Unbalanced'):
        analyze([dict(user=str(i), condition=c, trial=1, seconds=2) for i in range(5) for c in ['a','b']])
    p=tmp_path/'study.csv'
    p.write_text('user,trial,condition,seconds\nP1,1,object,1\np1,1,object,2\n')
    with pytest.raises(ValueError, match='Duplicate'):
        read_records(p)
