"""Compare rule/NLI/hybrid decisions separately and measure retrieval candidate recall."""
import argparse,csv,time
from pathlib import Path
from member2_intelligence import EngineConfig
from member2_intelligence.keyword_classifier import KeywordClassifier
from member2_intelligence.financial_rules import assess_pair
from member2_intelligence.contradiction_detector import NLIPredictor
from member2_intelligence.embeddings import MiniLMEncoder
from member2_intelligence.semantic_retrieval import SemanticRetriever
from member2_intelligence.evaluation import classification_metrics,save_report,plot_confusion


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dataset',type=Path)
    p.add_argument('--output',type=Path,default=Path('evaluation/reports/contradictions.json'))
    a=p.parse_args()
    with a.dataset.open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    from scripts.validate_dataset import validate_pairs
    validate_pairs(rows)
    if not rows or any(r['annotation_status'] not in ['human_annotated','adjudicated','synthetic_fixture'] for r in rows):
        raise ValueError('No verified pair labels')
    if len({r['data_origin'] for r in rows})!=1:raise ValueError('Evaluate genuine and synthetic cohorts separately')
    config=EngineConfig();nli=NLIPredictor(config);retriever=SemanticRetriever(MiniLMEncoder(config),top_k=config.top_k,threshold=config.similarity_threshold)
    keyword=KeywordClassifier();decisions=[];nli_expected=[];nli_predicted=[];expected=[];rule=[];hybrid=[];retrieved=0
    documents={}
    for r in rows:
        for side in ['a','b']:
            documents.setdefault(r['document_id'],{})[r[f'clause_{side}_id']]={'document_id':r['document_id'],
                'clause_id':r[f'clause_{side}_id'],'text':r[f'clause_{side}_text']}
    candidates=set();hybrid_candidates=set()
    for did,clauses in documents.items():
        for x,y,_ in retriever.pairs(list(clauses.values())):candidates.add((did,tuple(sorted([x['clause_id'],y['clause_id']]))))
        values=list(clauses.values())
        for i,x in enumerate(values):
            cat=keyword.predict_one(x['text'])['category']
            peers=[y for y in values[i+1:] if cat!='NON_FINANCIAL' and keyword.predict_one(y['text'])['category']==cat][:config.top_k]
            for y in peers:hybrid_candidates.add((did,tuple(sorted([x['clause_id'],y['clause_id']]))))
    hybrid_candidates |= candidates
    for r in rows:
        x={'text':r['clause_a_text'],**keyword.predict_one(r['clause_a_text'])};y={'text':r['clause_b_text'],**keyword.predict_one(r['clause_b_text'])}
        forward,reverse=nli.predict_pairs([(x['text'],y['text']),(y['text'],x['text'])])
        rd,_=assess_pair(x,y);hd,reason=assess_pair(x,y,forward,reverse,config.contradiction_threshold)
        if forward is None or reverse is None: hd='REQUIRES_REVIEW';reason='NLI token limit abstention'
        hit=(r['document_id'],tuple(sorted([r['clause_a_id'],r['clause_b_id']]))) in candidates
        hybrid_hit=(r['document_id'],tuple(sorted([r['clause_a_id'],r['clause_b_id']]))) in hybrid_candidates
        retrieved+=hit;expected.append(r['financial_assessment']);rule.append(rd);hybrid.append(hd)
        if forward and r['nli_label']:nli_expected.append(r['nli_label']);nli_predicted.append(forward['label'])
        decisions.append({'pair_id':r['pair_id'],'expected':r['financial_assessment'],'rule':rd,'hybrid':hd,
                          'nli_forward':forward,'nli_reverse':reverse,'candidate_retrieved':hit,'hybrid_candidate_retrieved':hybrid_hit,'reason':reason,
                          'context':r['applicability_context']})
    result={'data_origin':rows[0]['data_origin'],'rows':len(rows),'nli_coverage':len(nli_predicted)/len(rows),
            'semantic_labelled_pair_coverage':retrieved/len(rows),'rule':classification_metrics(expected,rule),
            'hybrid':classification_metrics(expected,hybrid),'nli':classification_metrics(nli_expected,nli_predicted) if nli_expected else None,
            'decisions':decisions,'false_positive_analysis':[d for d in decisions if d['hybrid']=='POSSIBLE_CONTRADICTION' and d['expected']!='POSSIBLE_CONTRADICTION']}
    result['end_to_end_flag_metrics']=classification_metrics(
        [r in {'POSSIBLE_CONTRADICTION','REQUIRES_REVIEW'} for r in expected],
        [d['hybrid_candidate_retrieved'] and d['hybrid'] in {'POSSIBLE_CONTRADICTION','REQUIRES_REVIEW'} for d in decisions])
    conditional=[i for i,r in enumerate(rows) if r['applicability_context'] in ['fixed versus floating','different periods','exception','different calculation bases']]
    if conditional:
        result['conditional_subset']={'rows':len(conditional),'hybrid':classification_metrics([expected[i] for i in conditional],[hybrid[i] for i in conditional])}
    save_report(result,a.output)
    for name in ['rule','hybrid','nli']:
        if result[name]:plot_confusion(result[name],a.output.parent.parent/'plots'/f'{a.output.stem}_{name}.png')
    print(a.output)


if __name__=='__main__':main()
