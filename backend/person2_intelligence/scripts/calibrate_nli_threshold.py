"""Select a raw-NLI threshold on verified validation scores only; never use test labels."""
import argparse,csv,json,hashlib
from pathlib import Path
from member2_intelligence.evaluation import binary_contradiction_metrics


def select_threshold(rows):
    if not rows or any(r['split']!='validation' or r['data_origin']!='genuine' or
        r['annotation_status'] not in {'human_annotated','adjudicated'} for r in rows):
        raise ValueError('Threshold selection requires genuine human-labelled validation rows only')
    if any(r['nli_label'] not in {'CONTRADICTION','ENTAILMENT','NEUTRAL'} for r in rows):
        raise ValueError('Invalid NLI target')
    expected=[r['nli_label']=='CONTRADICTION' for r in rows]
    if len(set(expected))!=2:raise ValueError('Need both contradiction and non-contradiction validation cases')
    scores=[float(r['contradiction_score']) for r in rows]
    if any(not 0<=s<=1 for s in scores):raise ValueError('Invalid score')
    trials=[{'threshold':t,**binary_contradiction_metrics(expected,[s>=t for s in scores])} for t in [.5,.6,.7,.8,.85,.9,.95]]
    best=max(trials,key=lambda r:(r['f1'],r['precision'],r['threshold']))
    return {'target':'raw NLI contradiction; not financial-assessment calibration','split':'validation',
        'rows':len(rows),'selected':best,'trials':trials,'heldout_test_evaluated':False}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('scores',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    with a.scores.open(encoding='utf-8',newline='') as f:report=select_threshold(list(csv.DictReader(f)))
    report['source_sha256']=hashlib.sha256(a.scores.read_bytes()).hexdigest()
    a.output.write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__=='__main__':main()
