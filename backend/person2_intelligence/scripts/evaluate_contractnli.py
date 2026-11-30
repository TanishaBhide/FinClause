"""Separate original document/hypothesis baseline, never converted into loan-pair labels.

Retrieve top 3 text windows per hypothesis without using gold evidence, run NLI, and
select the strongest non-neutral score above .8. Otherwise predict neutral. Fixed
engineering defaults, not tuned research parameters. Supports full splits or a smoke subset.
"""
import argparse,json,zipfile
from pathlib import Path
import numpy as np
from member2_intelligence import EngineConfig
from member2_intelligence.embeddings import MiniLMEncoder
from member2_intelligence.contradiction_detector import NLIPredictor
from member2_intelligence.evaluation import classification_metrics,save_report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--split',choices=['train','dev','test'],default='dev')
    p.add_argument('--limit-documents',type=int,default=1);p.add_argument('--output',type=Path,default=Path('evaluation/reports/contractnli_exploratory.json'))
    a=p.parse_args()
    with zipfile.ZipFile('data/raw/contract_nli.zip') as z:data=json.loads(z.read(f'contract-nli/{a.split}.json'))
    docs=data['documents'][:a.limit_documents] if a.limit_documents>0 else data['documents']
    cfg=EngineConfig();encoder=MiniLMEncoder(cfg);nli=NLIPredictor(cfg);predicted=[];expected=[];details=[]
    mapping={'Entailment':'ENTAILMENT','Contradiction':'CONTRADICTION','NotMentioned':'NEUTRAL'}
    for doc in docs:
        ids=nli.tokenizer.encode(doc['text'],add_special_tokens=False)
        windows=[nli.tokenizer.decode(ids[i:i+180],skip_special_tokens=True) for i in range(0,len(ids),140)]
        vectors=encoder.encode(windows)
        plan=[];all_pairs=[]
        for key,label in data['labels'].items():
            hypothesis=label['hypothesis'];q=encoder.encode([hypothesis])[0]
            indices=np.argsort(-(vectors@q))[:3]
            plan.append((key,indices,len(all_pairs)))
            all_pairs.extend((windows[int(i)],hypothesis) for i in indices)
        all_outputs=nli.predict_pairs(all_pairs)
        for key,indices,start in plan:
            outputs=all_outputs[start:start+len(indices)]
            candidates=[(score,name) for output in outputs if output for name,score in output['probabilities'].items() if name!='NEUTRAL']
            score,name=max(candidates,default=(0.,'NEUTRAL'))
            prediction=name if score>=.8 else 'NEUTRAL'
            gold=mapping[doc['annotation_sets'][0]['annotations'][key]['choice']]
            expected.append(gold);predicted.append(prediction)
            details.append({'document_id':doc['id'],'hypothesis_id':key,'gold':gold,'prediction':prediction,'selected_window_indices':[int(i) for i in indices]})
        print(f'ContractNLI: processed document {doc["id"]}; {len(expected)} hypotheses',flush=True)
    save_report({'dataset':'ContractNLI original document/hypothesis labels','split':a.split,
        'documents':len(docs),'hypotheses_evaluated':len(expected),'subset_selection':'first N documents in original split order',
        'method':'MiniLM top3 overlapping windows + DeBERTa NLI, .8 non-neutral aggregation',
        'gold_evidence_used_for_prediction':False,'evidence_span_task_evaluated':False,
        'research_validated':False,'metrics':classification_metrics(expected,predicted),'decisions':details},a.output)
    print(a.output)


if __name__=='__main__':main()
