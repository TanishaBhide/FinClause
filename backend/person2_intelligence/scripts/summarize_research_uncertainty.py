"""Document bootstrap for the fixed external test sample; no model inference."""
import json
from pathlib import Path
import numpy as np
from member2_intelligence.evaluation import save_report


def main():
    report=json.loads(Path('evaluation/reports/contractnli_targeted_test.json').read_text())
    rows=report['decisions'];ids=sorted({r['document_id'] for r in rows});rng=np.random.default_rng(42)
    cohorts=[[r for r in rows if r['document_id']==did] for did in ids];samples={name:[] for name in ['baseline','experimental']}
    for _ in range(1000):
        selected=[r for i in rng.integers(0,len(ids),len(ids)) for r in cohorts[i]]
        for name in samples:
            expected=np.array([r['gold']=='CONTRADICTION' for r in selected]);pred=np.array([r[name+'_prediction']=='CONTRADICTION' for r in selected])
            tp=np.sum(expected&pred);fp=np.sum(~expected&pred);fn=np.sum(expected&~pred)
            accuracy=np.mean([r['gold']==r[name+'_prediction'] for r in selected])
            samples[name].append([accuracy,tp/(tp+fp) if tp+fp else 0.,tp/(tp+fn) if tp+fn else 0.,2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.])
    intervals={name:{metric:list(map(float,np.percentile(np.array(values)[:,i],[2.5,97.5]))) for i,metric in enumerate(['accuracy','contradiction_precision','contradiction_recall','contradiction_f1'])} for name,values in samples.items()}
    save_report({'cohort':'external NDA official-test subset','method':'1000 document-cluster bootstrap replicates, percentile 95%, seed42',
        'documents':len(ids),'intervals':intervals,'limits':'Only eight document clusters; intervals are exploratory and do not establish general financial performance.'},
        'evaluation/reports/external_test_uncertainty.json')
    print(json.dumps(intervals,indent=2))


if __name__=='__main__':main()
