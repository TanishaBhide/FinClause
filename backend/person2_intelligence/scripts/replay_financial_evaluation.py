"""Evaluate changed rules against frozen synthetic cases and saved NLI scores."""
import csv,json
from pathlib import Path
from member2_intelligence.financial_rules import assess_pair
from member2_intelligence.keyword_classifier import KeywordClassifier
from member2_intelligence.evaluation import classification_metrics,binary_contradiction_metrics,save_report,plot_confusion


def main():
    old=json.loads(Path('evaluation/reports/synthetic_contradictions.json').read_text())
    with open('data/samples/synthetic_pairs.csv',encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    cache={x['pair_id']:x for x in old['decisions']};expected=[];rule=[];hybrid=[];details=[]
    classifier=KeywordClassifier()
    for r in rows:
        saved=cache[r['pair_id']]
        a={'text':r['clause_a_text'],**classifier.predict_one(r['clause_a_text'])}
        b={'text':r['clause_b_text'],**classifier.predict_one(r['clause_b_text'])}
        rd,_=assess_pair(a,b);hd,reason=assess_pair(a,b,saved['nli_forward'],saved['nli_reverse'])
        expected.append(r['financial_assessment']);rule.append(rd);hybrid.append(hd)
        details.append({'pair_id':r['pair_id'],'expected':expected[-1],'rule':rd,'hybrid':hd,'reason':reason})
    out={'data_origin':'synthetic','rows':len(rows),'inference_rerun':False,
        'nli_scores_source':'synthetic_contradictions.json; same texts and pinned model',
        'rule':classification_metrics(expected,rule),'hybrid':classification_metrics(expected,hybrid),
        'nli_original_target':old['nli'],'decisions':details,
        'nli_binary':binary_contradiction_metrics([r['nli_label']=='CONTRADICTION' for r in rows],
            [cache[r['pair_id']]['nli_forward']['label']=='CONTRADICTION' for r in rows]),
        'financial_binary':{name:binary_contradiction_metrics([x=='POSSIBLE_CONTRADICTION' for x in expected],
            [x=='POSSIBLE_CONTRADICTION' for x in pred]) for name,pred in [('rule',rule),('hybrid',hybrid)]},
        'target_warning':'Rule/hybrid target financial assessment. Standalone NLI target is original NLI labels. These macro-F1 values are not comparable targets.',
        'genuine_validation':{'status':'blocked','reason':'No independently verified financial pair labels'}}
    save_report(out,'evaluation/reports/final_contradictions.json')
    for name in ['rule','hybrid']:plot_confusion(out[name],f'evaluation/plots/final_contradictions_{name}.png')
    print('Saved replay evaluation; no DeBERTa inference repeated')


if __name__=='__main__':main()
