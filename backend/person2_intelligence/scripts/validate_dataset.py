"""Validate classification or pair annotations before training/evaluation."""
import argparse,csv
from pathlib import Path
from member2_intelligence.dataset_loader import load_dataset


def validate_pairs(rows):
    seen=set();groups={}
    endpoints=[]
    required={'pair_id','document_id','clause_a_id','clause_a_text','clause_b_id','clause_b_text',
              'nli_label','financial_assessment','applicability_context','annotation_reason','data_origin','annotation_status','split'}
    assessments={'','POSSIBLE_CONTRADICTION','REQUIRES_REVIEW','CONSISTENT_DIFFERENT_SCOPE','NO_CONFLICT_DETECTED'}
    for row in rows:
        if required-row.keys():raise ValueError('Missing pair columns')
        if not all(row[k] for k in ['pair_id','document_id','clause_a_id','clause_b_id','clause_a_text','clause_b_text']):raise ValueError('Empty identity/text')
        key=(row['document_id'],tuple(sorted([row['clause_a_id'],row['clause_b_id']])))
        if key in seen or row['clause_a_id']==row['clause_b_id']:raise ValueError('Duplicate/self pair')
        seen.add(key)
        if row['nli_label'] not in {'','ENTAILMENT','NEUTRAL','CONTRADICTION'}:raise ValueError('Invalid NLI label')
        if row['financial_assessment'] not in assessments:raise ValueError('Invalid financial assessment')
        if row['data_origin'] not in {'genuine','synthetic','modified'}:raise ValueError('Invalid origin')
        if row['annotation_status'] not in {'unannotated','needs_review','human_annotated','adjudicated','synthetic_fixture'}:raise ValueError('Invalid status')
        if row['annotation_status'] in {'human_annotated','adjudicated','synthetic_fixture'}:
            if not row['financial_assessment']:raise ValueError('Incomplete financial assessment')
            if not row['nli_label'] and row.get('nli_review_status')!='insufficient_context':raise ValueError('Incomplete NLI label or missing explicit context abstention')
        if row['split'] not in {'','train','validation','test'}:raise ValueError('Invalid split')
        if groups.setdefault(row['document_id'],row['split'])!=row['split']:raise ValueError('Document pair leakage')
        for side in ['a','b']:endpoints.append((row['split'],row[f'clause_{side}_text']))
    from difflib import SequenceMatcher
    from member2_intelligence.dataset_validator import canonical
    for i,(split,text) in enumerate(endpoints):
        for other_split,other_text in endpoints[i+1:]:
            if split and other_split and split!=other_split and SequenceMatcher(None,canonical(text),canonical(other_text)).ratio()>=.92:
                raise ValueError('Pair endpoint near-duplicate leakage across splits')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dataset',type=Path);p.add_argument('--pairs',action='store_true')
    a=p.parse_args()
    if a.pairs:
        with a.dataset.open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
        validate_pairs(rows)
    else:rows=load_dataset(a.dataset)
    print(f'Validated {len(rows)} rows. Validation does not confer human annotation status.')


if __name__=='__main__':main()
