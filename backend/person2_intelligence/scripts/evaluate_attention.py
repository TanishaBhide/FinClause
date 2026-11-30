"""Evaluate supplied attention/KFS labels independently from contradiction labels."""
import argparse,json
from pathlib import Path
from member2_intelligence import FinancialIntelligenceEngine
from member2_intelligence.evaluation import classification_metrics,save_report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dataset',type=Path)
    p.add_argument('--output',type=Path,default=Path('evaluation/reports/attention.json'));a=p.parse_args()
    data=json.loads(a.dataset.read_text(encoding='utf-8'))
    if data['annotation_status'] not in ['human_annotated','adjudicated','synthetic_fixture']:raise ValueError('Unverified labels')
    result=FinancialIntelligenceEngine(mode='rules').analyze(data['document'])
    expected=[];predicted=[];kfs_expected=[];kfs_predicted=[]
    for row in result['classified_clauses']:
        gold=data['labels'][row['clause_id']]
        expected.append(gold['attention_flag']);predicted.append(row['attention_flag'])
        if 'disclosure_status' in gold:kfs_expected.append(gold['disclosure_status']);kfs_predicted.append(row['disclosure_status'])
    report={'data_origin':data['data_origin'],'rows':len(expected),'mode':'rules','attention':classification_metrics(expected,predicted)}
    if kfs_expected:report['kfs']=classification_metrics(kfs_expected,kfs_predicted)
    save_report(report,a.output);print(a.output)


if __name__=='__main__':main()
