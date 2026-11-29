"""Clean local genuine candidates; create weak suggestions and human review queues."""
import csv,json,hashlib,argparse
from collections import Counter
from pathlib import Path
from difflib import SequenceMatcher
from member2_intelligence.annotation_workflow import clean_candidates,balanced_queue,verified_export
from member2_intelligence.dataset_validator import canonical
from member2_intelligence.keyword_classifier import KeywordClassifier


def read(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def write(path,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if not rows:raise ValueError(f'No rows to write: {path}')
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));w.writeheader();w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',default='data/annotated/expanded_candidates.csv')
    p.add_argument('--reviewed');p.add_argument('--clauses',type=int,default=400);p.add_argument('--pairs',type=int,default=200)
    a=p.parse_args();rows=read(a.input);dest=Path('data/review')
    if a.reviewed:
        write(dest/'verified_clauses.csv',verified_export(read(a.reviewed),rows));return
    clean,quarantine=clean_candidates(rows)
    manifest={r['document_id']:r for r in read('data/manifests/documents.csv')}
    keyword=KeywordClassifier()
    for r in clean+quarantine:r['document_sha256']=manifest[r['document_id']]['sha256']
    write(dest/'cleaned_candidates.csv',clean);write(dest/'quarantined_candidates.csv',quarantine)
    from member2_intelligence.clause_classifier import SVMClassifier
    tfidf=SVMClassifier.load('models/smoke_tfidf.joblib')
    predictions=tfidf.predict([r['clause_text'] for r in clean])
    for row,pred in zip(clean,predictions):
        rule=keyword.predict_one(row['clause_text'])
        disagreement=rule['category']!=pred['category']
        row.update(suggested_label=rule['category'],rule_suggested_label=rule['category'],
            tfidf_suggested_label=pred['category'],suggested_confidence='',tfidf_confidence=pred['classification_confidence'],
            confidence_source='synthetic-trained TF-IDF; not genuine-domain calibrated',
            label_status='machine_weak',verified_label='',verified_secondary_labels='[]',review_status='ambiguous' if disagreement else 'unverified',
            reviewer_id='',review_notes='',review_priority=2*disagreement+1-pred['classification_confidence'],
            phenomenon_tags=';'.join(tag for tag,pattern in {'default':r'default|insolven',
                'conditional':r'if |unless|subject to|provided|except','repayment':r'repay|instal|tenure'}.items()
                if __import__('re').search(pattern,row['clause_text'],__import__('re').I)))
    queue=balanced_queue(clean,a.clauses)
    # Existing pinned pretrained encoder plus synthetic SVM are suggestions only.
    from member2_intelligence import EngineConfig
    from member2_intelligence.embeddings import MiniLMEncoder
    model=SVMClassifier.load('models/smoke_minilm.joblib',MiniLMEncoder(EngineConfig()))
    for row,pred in zip(queue,model.predict([r['clause_text'] for r in queue])):
        row.update(minilm_suggested_label=pred['category'],minilm_confidence=pred['classification_confidence'])
        if pred['category']!=row['suggested_label']:
            row['review_status']='ambiguous';row['review_priority']+=2
    queue.sort(key=lambda r:(-r['review_priority'],r['clause_id']))
    write(dest/'clause_review_queue.csv',queue)
    lookup={r['clause_id']:r for r in clean};pairs=[];rejected=0;seen=set()
    originals=read('data/annotated/genuine_pair_candidates.csv')
    candidates=[(r['pair_id'],r['clause_a_id'],r['clause_b_id'],'original_queue') for r in originals]
    # Add bounded candidates from the cleaned expanded corpus; labels stay blank.
    for i,left in enumerate(clean):
        peers=[r for r in clean[i+1:] if r['document_id']==left['document_id'] and
               r['suggested_label']==left['suggested_label']][:3]
        candidates.extend((f'REVIEW_{left["clause_id"]}_{r["clause_id"]}',left['clause_id'],r['clause_id'],'category_candidate') for r in peers)
    for pid,aid,bid,origin in candidates:
        if aid not in lookup or bid not in lookup:rejected+=origin=='original_queue';continue
        left,right=lookup[aid],lookup[bid];identity=tuple(sorted([aid,bid]))
        if identity in seen:continue
        seen.add(identity)
        from member2_intelligence.financial_rules import assess_pair
        assessment,reason=assess_pair({'text':left['clause_text'],'category':left['suggested_label']},
            {'text':right['clause_text'],'category':right['suggested_label']})
        pairs.append(dict(pair_id=pid,document_id=left['document_id'],lender=left['lender'],
            clause_a_id=aid,clause_b_id=bid,clause_a_text=left['clause_text'],clause_b_text=right['clause_text'],
            clause_a_page=left['page_number'],clause_b_page=right['page_number'],source_url=left['source_url'],
            document_sha256=left['document_sha256'],nli_label='',financial_assessment='',
            pair_category='',relevance_label='',verified_label='',suggested_financial_assessment=assessment,
            suggestion_reason=reason,suggested_confidence='',annotation_status='unannotated',
            label_status='machine_weak',review_status='unverified',reviewer_id='',review_notes='',
            data_origin='genuine',split='',applicability_context='',annotation_reason='',candidate_source=origin,
            review_priority=2*(assessment=='REQUIRES_REVIEW')+3*(assessment=='POSSIBLE_CONTRADICTION')+
                int(left['suggested_label']!=right['suggested_label'])))
    # Interleave lenders, preserving high-priority cases within each lender.
    buckets={d:sorted([r for r in pairs if r['document_id']==d],key=lambda r:-r['review_priority']) for d in sorted({r['document_id'] for r in pairs})}
    selected=[]
    while buckets and len(selected)<a.pairs:
        for d in list(buckets):
            if len(selected)==a.pairs:break
            selected.append(buckets[d].pop(0))
            if not buckets[d]:del buckets[d]
    write(dest/'pair_review_queue.csv',selected)
    write(dest/'cleaned_pair_candidates.csv',pairs)
    report={'input_rows':len(rows),'cleaned_rows':len(clean),'quarantined_rows':len(quarantine),
        'quality_issue_counts':dict(Counter(x for r in quarantine for x in r['quality_issues'].split(';'))),
        'clause_queue':len(queue),'suggested_class_distribution':dict(Counter(r['suggested_label'] for r in queue)),
        'clause_queue_lenders':dict(Counter(r['lender'] for r in queue)),
        'pair_queue':len(selected),'cleaned_pair_candidates':len(pairs),'original_pairs':len(originals),
        'original_pairs_excluded_for_endpoint_quality':rejected,'human_verified_clauses':0,'human_verified_pairs':0,
        'input_sha256':hashlib.sha256(Path(a.input).read_bytes()).hexdigest(),
        'limits':['Heuristic quality filtering is not manual certification.',
            'Near duplicates remain for human comparison; grouped splitting must merge them before training.',
            'Queues are purposive annotation samples, not an independently sampled test set.',
            'Default maps to OTHER_FINANCIAL_OBLIGATION; conditional is an orthogonal tag, not a new class.']}
    Path('evaluation/reports/dataset_quality.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
