"""Analyze the frozen NDA benchmark without rerunning or tuning inference."""
import json, zipfile, re
from collections import Counter, defaultdict
from pathlib import Path
from transformers import AutoTokenizer
from member2_intelligence import EngineConfig


def main():
    report=json.loads(Path('evaluation/reports/contractnli_dev.json').read_text())
    with zipfile.ZipFile('data/raw/contract_nli.zip') as z:
        data=json.loads(z.read('contract-nli/dev.json'))
    docs={d['id']:d for d in data['documents']}
    cfg=EngineConfig()
    tokenizer=AutoTokenizer.from_pretrained(cfg.nli_model,revision=cfg.nli_revision,
        cache_dir=cfg.cache_dir,local_files_only=True)
    offsets={}
    stats=defaultdict(Counter); errors=[]
    for row in report['decisions']:
        doc=docs[row['document_id']]; key=row['hypothesis_id']
        annotation=doc['annotation_sets'][0]['annotations'][key]
        if doc['id'] not in offsets:
            offsets[doc['id']]=tokenizer(doc['text'],add_special_tokens=False,return_offsets_mapping=True)['offset_mapping']
        tokens=offsets[doc['id']]
        windows=[(tokens[i*140][0],tokens[min(i*140+179,len(tokens)-1)][1]) for i in row['selected_window_indices']]
        spans=[doc['spans'][i] for i in annotation['spans']]
        overlap=any(max(a,c)<min(b,d) for a,b in spans for c,d in windows)
        evidence=' '.join(doc['text'][a:b] for a,b in spans)
        tags=[name for name,pat in {'negation':r'\bnot\b|\bno\b|\bnever\b',
            'exception':r'except|unless|provided|notwithstanding',
            'numbers':r'\d', 'temporal':r'terminat|surviv|after|before'}.items() if re.search(pat,evidence,re.I)]
        wrong=row['gold']!=row['prediction']
        stats[key]['total']+=1;stats[key]['errors']+=int(wrong)
        if spans:
            stats['evidence_diagnostic']['labelled_cases']+=1
            stats['evidence_diagnostic']['any_overlap']+=int(overlap)
            stats['evidence_diagnostic']['errors_with_overlap']+=int(wrong and overlap)
            stats['evidence_diagnostic']['errors_without_overlap']+=int(wrong and not overlap)
        if wrong:
            errors.append({**row,'hypothesis':data['labels'][key]['hypothesis'],
                'gold_evidence_for_posthoc_analysis_only':evidence,
                'retrieved_window_any_gold_overlap':overlap if spans else None,'heuristic_tags':tags})
    result={'cohort':'external NDA dev; frozen baseline','inference_rerun':False,
        'metrics':report['metrics'],'per_hypothesis':dict(stats),'errors':errors,
        'limitations':['Any character overlap is a lenient retrieval diagnostic, not full evidence recall.',
            'Tags are automatic diagnostics, not human-adjudicated failure causes.',
            'Original report stores no per-window probabilities; threshold recalibration cannot be done from it.',
            'No financial repayment/foreclosure accuracy can be inferred from NDA labels.'],
        'engineering_findings':['Most missed contradictions become neutral (67 of 95 contradiction gold cases).',
            'Fixed top-three windows can lose surrounding exceptions; max non-neutral aggregation can select an irrelevant window.',
            'Financial rules compare raw amount strings, treating INR/Rs formatting differences as numerical differences.',
            'Borrower categories and fee calculation periods need explicit conservative scope handling.']}
    Path('evaluation/reports/contractnli_error_analysis.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({'errors':len(errors),'evidence_diagnostic':dict(stats['evidence_diagnostic'])}))


if __name__=='__main__':main()
