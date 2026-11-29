"""Inspect CUAD answers without relabelling, and prepare genuine unlabelled loan pairs."""
import csv,json,zipfile
from pathlib import Path
from member2_intelligence.keyword_classifier import KeywordClassifier


def main():
    with zipfile.ZipFile('data/raw/cuad.zip') as archive:
        data=json.loads(archive.read('CUADv1.json'))
    rows=[]
    for doc in data['data']:
        for para in doc['paragraphs']:
            for qa in para['qas']:
                category=qa['id'].split('__')[-1]
                if not any(x.lower() in category.lower() for x in ['Cap On Liability','Uncapped Liability','Liquidated Damages','Governing Law']):continue
                for answer in qa['answers']:
                    rows.append({'document_title':doc['title'],'original_category':category,'text':answer['text'],
                        'answer_start':answer['answer_start'],'finclause_label':'','mapping_status':'requires_human_review',
                        'source':'CUAD v1, The Atticus Project, CC BY 4.0','data_origin':'genuine_supplementary'})
    with open('data/annotated/cuad_review_candidates.csv','w',encoding='utf-8',newline='') as f:
        fields=['document_title','original_category','text','answer_start','finclause_label','mapping_status','source','data_origin']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    with open('data/annotated/genuine_candidates.csv',encoding='utf-8',newline='') as f:clauses=list(csv.DictReader(f))
    classifier=KeywordClassifier();pairs=[]
    for i,a in enumerate(clauses):
        if len(a['clause_text'])>1800:continue
        label=classifier.predict_one(a['clause_text'])['category']
        if label=='NON_FINANCIAL':continue
        peers=[b for b in clauses[i+1:] if b['document_id']==a['document_id'] and len(b['clause_text'])<=1800
               and classifier.predict_one(b['clause_text'])['category']==label][:2]
        for b in peers:
            pairs.append(dict(pair_id=f'GEN_PAIR_{len(pairs)+1}',document_id=a['document_id'],
                clause_a_id=a['clause_id'],clause_a_text=a['clause_text'],clause_b_id=b['clause_id'],clause_b_text=b['clause_text'],
                nli_label='',financial_assessment='',applicability_context='',annotation_reason='',
                data_origin='genuine',annotation_status='unannotated',split=''))
    with open('data/annotated/genuine_pair_candidates.csv','w',encoding='utf-8',newline='') as f:
        fields=list(pairs[0]) if pairs else next(csv.reader(open('data/annotated/pair_annotation_template.csv')))
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(pairs)
    print(f'CUAD review answers: {len(rows)}; unlabelled genuine pair candidates: {len(pairs)}')


if __name__=='__main__':main()
