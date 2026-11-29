"""Replay synthetic financial ablations; never call these genuine-data results."""
import json,csv
from unittest.mock import patch
from member2_intelligence import financial_rules as rules
from member2_intelligence.keyword_classifier import KeywordClassifier
from member2_intelligence.evaluation import classification_metrics,binary_contradiction_metrics,save_report


def main():
    with open('data/samples/synthetic_pairs.csv',encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    cached={r['pair_id']:r for r in json.load(open('evaluation/reports/synthetic_contradictions.json'))['decisions']}
    keyword=KeywordClassifier();expected=[r['financial_assessment'] for r in rows];results={}
    for mode in ['full','without_numerical_normalization','without_rate_scope','without_reverse_nli','without_nli']:
        predictions=[]
        for row in rows:
            a={'text':row['clause_a_text'],**keyword.predict_one(row['clause_a_text'])}
            b={'text':row['clause_b_text'],**keyword.predict_one(row['clause_b_text'])}
            cached_row=cached[row['pair_id']];f=cached_row['nli_forward'];r=cached_row['nli_reverse']
            if mode=='without_reverse_nli':r=None
            if mode=='without_nli':f=r=None
            if mode=='without_numerical_normalization':
                with patch.object(rules,'quantity_signature',lambda t:set(rules.AMOUNT.findall(t))):pred=rules.assess_pair(a,b,f,r)[0]
            elif mode=='without_rate_scope':
                with patch.object(rules,'rate_scope',lambda t:set()):pred=rules.assess_pair(a,b,f,r)[0]
            else:pred=rules.assess_pair(a,b,f,r)[0]
            predictions.append(pred)
        results[mode]={'financial_target':classification_metrics(expected,predictions),
            'binary':binary_contradiction_metrics([x=='POSSIBLE_CONTRADICTION' for x in expected],[x=='POSSIBLE_CONTRADICTION' for x in predictions]),
            'predictions':predictions,'review_rate':sum(x=='REQUIRES_REVIEW' for x in predictions)/len(rows)}
    # Final-decision mapping for standalone NLI is heuristic, but evaluated on the
    # same binary financial target so comparison is explicitly equivalent.
    nli_predictions=[cached[r['pair_id']]['nli_forward']['label']=='CONTRADICTION' for r in rows]
    standalone=binary_contradiction_metrics([x=='POSSIBLE_CONTRADICTION' for x in expected],nli_predictions)
    save_report({'cohort':'eight synthetic development pairs; not independently verified','results':results,
        'standalone_nli_as_financial_binary':standalone,
        'mapping':'NLI CONTRADICTION maps to binary possible financial contradiction for this explicit diagnostic only.',
        'context_expansion_ablation':{'status':'unsupported','reason':'No verified financial context-expanded pair labels; NDA pilot conflates window/retrieval changes.'},
        'genuine_financial_ablation':{'status':'blocked','reason':'Zero independently verified financial pair labels'},
        'limits':'Small fixtures are insensitive to several components; equal scores do not establish those components are unnecessary.'},
        'evaluation/reports/research_ablations.json')
    # Explain the unchanged KFS fixture disagreement without relabelling it.
    save_report({'cohort':'four synthetic KFS cases','previous_status_accuracy':1.,'current_status_accuracy':.75,
        'case':'C001','agreement':'A processing fee of 2% shall apply.',
        'kfs':'Processing fee: 2% of the loan amount.','old_fixture_target':'POSSIBLE_MATCH',
        'current_prediction':'INSUFFICIENT_CONTEXT','analysis':'Equal values do not establish equal calculation bases; one text omits the base. Conservative abstention is intended. The fixture target is preserved, so the measured decline is retained.',
        'human_review_needed':True,'genuine_paired_kfs_count':0,
        'genuine_precision_recall_f1':None,'evidence_inventory':'data/review/kfs_evidence_review.csv'},'evaluation/reports/kfs_research_validation.json')
    print('Saved synthetic ablations and KFS disagreement analysis')


if __name__=='__main__':main()
