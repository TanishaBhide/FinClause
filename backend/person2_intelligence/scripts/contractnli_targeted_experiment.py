"""Small frozen dev/test experiment; saved probabilities make threshold analysis cheap."""
import json,zipfile,random,hashlib
from pathlib import Path
import numpy as np
import torch
from member2_intelligence import EngineConfig
from member2_intelligence.embeddings import MiniLMEncoder
from member2_intelligence.contradiction_detector import NLIPredictor
from member2_intelligence.research_retrieval import rank_windows,aggregate_nli
from member2_intelligence.evaluation import classification_metrics,binary_contradiction_metrics,save_report,plot_confusion


def measures(rows,predictions):
    expected=[r['gold'] for r in rows]
    b=binary_contradiction_metrics([x=='CONTRADICTION' for x in expected],[x=='CONTRADICTION' for x in predictions])
    b['false_negative_rate']=b['fn']/(b['fn']+b['tp']) if b['fn']+b['tp'] else None
    return {'classification':classification_metrics(expected,predictions),'contradiction':b}


def main():
    torch.set_num_threads(4)
    with zipfile.ZipFile('data/raw/contract_nli.zip') as z:
        datasets={s:json.loads(z.read(f'contract-nli/{s}.json')) for s in ['dev','test']}
    path=Path('data/research/contractnli_experiment_plan.json');path.parent.mkdir(exist_ok=True)
    if not path.exists():
        plan={'seed':42,'dev_ids':random.Random(42).sample(sorted(d['id'] for d in datasets['dev']['documents']),4),
            'test_ids':random.Random(43).sample(sorted(d['id'] for d in datasets['test']['documents']),8),
            'threshold_grid':[.5,.65,.8],'method':'320-token windows, stride 240, lexical/semantic RRF k=60, top3',
            'test_policy':'Official test subset IDs frozen before tuning; one final evaluation. Remaining official test documents untouched.',
            'archive_sha256':hashlib.sha256(Path('data/raw/contract_nli.zip').read_bytes()).hexdigest()}
        path.write_text(json.dumps(plan,indent=2))
    plan=json.loads(path.read_text());cfg=EngineConfig();encoder=MiniLMEncoder(cfg);nli=NLIPredictor(cfg)
    cache=Path('.cache/research_nli');cache.mkdir(exist_ok=True)
    mapping={'Contradiction':'CONTRADICTION','Entailment':'ENTAILMENT','NotMentioned':'NEUTRAL'}
    original=json.loads(Path('evaluation/reports/contractnli_dev.json').read_text())
    old={(r['document_id'],r['hypothesis_id']):r['prediction'] for r in original['decisions']}
    phases={}
    selected=None
    for split in ['dev','test']:
        results=[]
        for doc in datasets[split]['documents']:
            if doc['id'] not in plan[f'{split}_ids']:continue
            key=hashlib.sha256(json.dumps([doc['text'],cfg.to_dict(),plan['method'],split],sort_keys=True).encode()).hexdigest()
            cached=cache/f'{key}.json'
            if cached.exists():records=json.loads(cached.read_text())
            else:
                ids=nli.tokenizer.encode(doc['text'],add_special_tokens=False)
                windows=[nli.tokenizer.decode(ids[i:i+320],skip_special_tokens=True) for i in range(0,len(ids),240)]
                labels=datasets[split]['labels'];keys=list(labels);hypotheses=[labels[k]['hypothesis'] for k in keys]
                ranks=rank_windows(hypotheses,windows,encoder,'hybrid')[:,:3]
                pairs=[(windows[int(i)],h) for h,row in zip(hypotheses,ranks) for i in row]
                outputs=nli.predict_pairs(pairs);records=[]
                # Baseline dev decisions already exist. Official test baseline is new.
                baseline=[]
                if split=='test':
                    small=[nli.tokenizer.decode(ids[i:i+180],skip_special_tokens=True) for i in range(0,len(ids),140)]
                    order=rank_windows(hypotheses,small,encoder,'semantic')[:,:3]
                    baseline=nli.predict_pairs([(small[int(i)],h) for h,row in zip(hypotheses,order) for i in row])
                for j,k in enumerate(keys):
                    predicted=aggregate_nli(baseline[j*3:(j+1)*3],.8) if split=='test' else old[(doc['id'],k)]
                    gold=mapping[doc['annotation_sets'][0]['annotations'][k]['choice']]
                    records.append({'document_id':doc['id'],'hypothesis_id':k,'gold':gold,'baseline_prediction':predicted,
                        'window_outputs':outputs[j*3:(j+1)*3],'window_indices':[int(i) for i in ranks[j]],
                        'abstained_windows':sum(x is None for x in outputs[j*3:(j+1)*3])})
                cached.write_text(json.dumps(records),encoding='utf-8')
            results.extend(records)
            print(f'{split}: document {doc["id"]}, {len(results)} hypotheses',flush=True)
        phases[split]=results
        if split=='dev':
            trials=[{'threshold':t,**measures(results,[aggregate_nli(r['window_outputs'],t) for r in results])} for t in plan['threshold_grid']]
            # Selection uses dev labels only, prioritizing contradiction F1, then macro F1.
            best=max(trials,key=lambda x:(x['contradiction']['f1'],x['classification']['classification_report']['macro avg']['f1-score']))
            selected=best['threshold']
            save_report({'plan':plan,'trials':trials,'selected_threshold':selected,'test_labels_used':False},'evaluation/reports/contractnli_tuning.json')
            print(f'Frozen threshold {selected}; beginning official test subset',flush=True)
    rows=phases['test'];current=[aggregate_nli(r['window_outputs'],selected) for r in rows]
    report={'cohort':'external NDA official test subset; not financial-domain performance','plan':plan,
        'selected_threshold':selected,'test_documents':len(plan['test_ids']),'test_hypotheses':len(rows),
        'baseline':measures(rows,[r['baseline_prediction'] for r in rows]),'experimental':measures(rows,current),
        'same_method_default_threshold':measures(rows,[aggregate_nli(r['window_outputs'],.8) for r in rows]),
        'coverage':sum(any(x for x in r['window_outputs']) for r in rows)/len(rows),
        'abstention_rate':sum(all(x is None for x in r['window_outputs']) for r in rows)/len(rows),
        'decisions':[{**r,'experimental_prediction':p} for r,p in zip(rows,current)],
        'deployment':'Research-only opt-in. No engine default or financial threshold changed.',
        'limits':'Small document sample; selection and aggregation effects not isolated. Reverse entailment is not a valid NDA document/hypothesis target; inference here remains directional.'}
    save_report(report,'evaluation/reports/contractnli_targeted_test.json')
    for name in ['baseline','experimental']:plot_confusion(report[name]['classification'],f'evaluation/plots/contractnli_targeted_{name}.png')
    print(json.dumps({k:report[k] for k in ['selected_threshold','baseline','experimental']},indent=2))


if __name__=='__main__':main()
