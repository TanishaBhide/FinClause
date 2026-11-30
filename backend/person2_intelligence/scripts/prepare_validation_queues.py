"""Prepare evidence/relevance annotation tasks without manufacturing judgments."""
import json
from pathlib import Path
from scripts.prepare_review import read,write


def main():
    allrows=read('data/annotated/expanded_candidates.csv')
    clean=read('data/review/cleaned_candidates.csv')
    pairs=read('data/review/pair_review_queue.csv')
    write('data/review/relevance_review_queue.csv',[{k:r[k] for k in ['pair_id','document_id','lender','clause_a_id','clause_a_text',
        'clause_a_page','clause_b_id','clause_b_text','clause_b_page','source_url','document_sha256']}|
        {'relevance_label':'','review_status':'unverified','reviewer_id':'','review_notes':'',
         'pool_completeness':'partial_candidate_pool; exhaustively judge a locked corpus before Recall@K'} for r in pairs])
    # These page references are inspected embedded KFS templates, not completed borrower KFSs.
    pages={'SMFG':{'6','7'},'AXIS_FIN':{'26','27'},'AU':{'16'}}
    evidence=[]
    for r in allrows:
        if r['document_id'] in pages and r['page_number'] in pages[r['document_id']]:
            evidence.append({**r,'evidence_type':'embedded_KFS_template_fragment','verified_label':'',
                'review_status':'unverified','reviewer_id':'','template_warning':'Some borrower-specific amounts are blank; not a completed KFS'})
    write('data/review/kfs_evidence_review.csv',evidence)
    write('data/review/attention_review_queue.csv',[{**r,'verified_attention':'','verified_attention_kind':'',
        'review_status':'unverified','reviewer_id':'','review_notes':''} for r in clean[:100]])
    # Find very similar candidates for review. This does not replace the exhaustive
    # SequenceMatcher document union in grouped_split before any actual training.
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    vectors=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5)).fit_transform([r['clause_text'] for r in clean])
    scores=cosine_similarity(vectors);near=[]
    for i,left in enumerate(clean):
        for j in range(i+1,len(clean)):
            if scores[i,j]>=.92:
                near.append({'clause_a_id':left['clause_id'],'clause_b_id':clean[j]['clause_id'],
                    'document_a_id':left['document_id'],'document_b_id':clean[j]['document_id'],
                    'character_tfidf_similarity':float(scores[i,j]),'review_status':'unverified',
                    'action':'Compare obligations and quantities; do not remove financial differences as duplicates'})
    Path('data/review/near_duplicate_review.json').write_text(json.dumps(near,indent=2),encoding='utf-8')
    report={'kfs_template_fragments':len(evidence),'completed_borrower_kfs_pairs':0,
        'verified_attention_judgments':0,'verified_relevance_judgments':0,'near_duplicate_candidates':len(near),
        'kfs_status':'INSUFFICIENT_EVIDENCE for genuine mismatch accuracy; human pairing and completeness review required'}
    Path('evaluation/reports/genuine_validation_readiness.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':main()
