"""Freeze genuine-text cohorts, weak targets and a prediction-free blind test packet."""
import csv,hashlib,json,re
from collections import Counter
from pathlib import Path
from scripts.prepare_review import read,write
from member2_intelligence.dataset_validator import grouped_split,validate_rows,near_duplicate
from member2_intelligence.keyword_classifier import KeywordClassifier,PATTERNS


def main():
    rows=read('data/review/cleaned_candidates.csv');allrows=read('data/annotated/expanded_candidates.csv')
    manifest={r['document_id']:r for r in read('data/manifests/documents.csv')}
    for did in {r['document_id'] for r in rows}:
        m=manifest[did];assert hashlib.sha256(Path(m['local_file_location']).read_bytes()).hexdigest()==m['sha256']
    for r in rows:
        m=manifest[r['document_id']]
        assert r['source_url']==m['source_url'] and r['lender']==m['institution'] and 0<int(r['page_number'])<=int(m['pages'])
    dest=Path('data/research');dest.mkdir(exist_ok=True)
    original_count=len(rows)
    # The initial document-union split put 603 of 838 rows into validation.
    # Deduplicate clause components first, before any fitting or metric inspection.
    parent=list(range(len(rows)))
    def root(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i,left in enumerate(rows):
        for j in range(i+1,len(rows)):
            if near_duplicate(left['clause_text'],rows[j]['clause_text']):parent[root(j)]=root(i)
    representatives={};excluded=[];retained=[]
    for i,r in enumerate(rows):
        group=root(i)
        if group not in representatives:representatives[group]=r['clause_id'];retained.append(r)
        else:excluded.append({**r,'duplicate_representative':representatives[group],'exclusion_reason':'near-duplicate component; source retained for review'})
    rows=retained
    if excluded:write(dest/'excluded_near_duplicates.csv',excluded)
    split_path=dest/'split_manifest_v2.json'
    source_hash=hashlib.sha256(Path('data/review/cleaned_candidates.csv').read_bytes()).hexdigest()
    if split_path.exists():
        plan=json.loads(split_path.read_text());assert plan['source_sha256']==source_hash,'Source changed: version the experiment explicitly'
        for r in rows:r['split']=plan['document_assignments'][r['document_id']]
    else:
        rows=grouped_split(rows,seed=42,holdout_lenders=True)
        plan={'seed':42,'source_sha256':source_hash,'method':'lender grouping with near-duplicate document union; seeded 70/15/15 group allocation',
            'document_assignments':{r['document_id']:r['split'] for r in rows},'test_locked_before_training':True}
        split_path.write_text(json.dumps(plan,indent=2),encoding='utf-8')
    keyword=KeywordClassifier();by_page={}
    for r in allrows:by_page.setdefault((r['document_id'],r['page_number']),[]).append(r)
    for r in rows:
        pred=keyword.predict_one(r['clause_text']);labels=[k for k,p in PATTERNS.items() if re.search(p,r['clause_text'],re.I)]
        page=by_page[(r['document_id'],r['page_number'])];index=next(i for i,x in enumerate(page) if x['clause_id']==r['clause_id'])
        r.update(primary_label=pred['category'],secondary_labels=json.dumps(pred['secondary_labels']),annotation_status='machine_weak',
            label_origin='ordered_keyword_teacher_v1',annotation_confidence='',human_verification_status='unverified',
            supporting_reason='Matched ordered financial patterns: '+', '.join(labels) if labels else 'No financial pattern matched; NON_FINANCIAL is an unverified default.',
            ambiguity_flag=str(len(labels)>1 or not labels).lower(),document_sha256=manifest[r['document_id']]['sha256'],
            context_before=page[index-1]['clause_text'] if index else '',context_after=page[index+1]['clause_text'] if index+1<len(page) else '',
            context_status='adjacent source fragments for human review only; applicability unverified')
    validate_rows(rows,training=True,allow_weak=True);write(dest/'weak_labels.csv',rows)
    uncertain=[r for r in rows if r['ambiguity_flag']=='true'];write(dest/'uncertain_samples.csv',uncertain)
    fields=['document_id','clause_id','lender','page_number','clause_text','source_url','document_sha256','split','context_before','context_after','context_status']
    blind=[{**{k:r[k] for k in fields},'verified_label':'','verified_secondary_labels':'[]','reviewer_id':'','review_status':'unverified','review_notes':''}
           for r in rows if r['split']=='test']
    write(dest/'blind_test_review.csv',blind)
    # An empty template is an honest separate verified-data artifact.
    if not (dest/'human_verified_labels.csv').exists():
        with (dest/'human_verified_labels.csv').open('w',encoding='utf-8',newline='') as f:
            csv.DictWriter(f,fieldnames=list(rows[0])).writeheader()
    categories=list(PATTERNS)+['NON_FINANCIAL']
    (dest/'annotation_categories.json').write_text(json.dumps({'categories':categories,
        'financial_targets':['GENUINE_INCONSISTENCY','CONSISTENT_OBLIGATION','CONDITIONAL_DIFFERENCE','EXCEPTION','UNRELATED','INSUFFICIENT_CONTEXT'],
        'review_statuses':['unverified','ambiguous','human_verified','adjudicated']},indent=2))
    report={'source_rows':original_count,'rows':len(rows),'near_duplicate_exclusions':len(excluded),
        'split_version':'v2; replaced initial allocation before any model fitting; no metrics used for resplitting',
        'provenance_hashes_verified':len({r['document_id'] for r in rows}),
        'human_verified':0,'weak_labels':len(rows),'uncertain':len(uncertain),'blind_test_rows':len(blind),
        'splits':{s:{'rows':sum(r['split']==s for r in rows),'lenders':sorted({r['lender'] for r in rows if r['split']==s}),
            'classes':dict(Counter(r['primary_label'] for r in rows if r['split']==s))} for s in ['train','validation','test']},
        'quarantine_recovered':0,'recovery_reason':'No automatic text repair justified without PDF transcription review',
        'teacher_warning':'Keyword performance against its own targets is tautological. Weak agreement is not financial accuracy.'}
    Path('evaluation/reports/research_cohorts.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
