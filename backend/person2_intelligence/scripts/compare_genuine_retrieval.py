"""Compare retrieval on genuine text with explicitly weak topic-proxy judgments."""
import json,time,statistics
from pathlib import Path
import numpy as np
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from scripts.prepare_review import read,write
from member2_intelligence import EngineConfig
from member2_intelligence.embeddings import MiniLMEncoder
from member2_intelligence.evaluation import retrieval_metrics,save_report


def main():
    torch.set_num_threads(4)
    rows=read('data/research/weak_labels.csv');texts=[r['clause_text'] for r in rows]
    queries=[]
    for did in sorted({r['document_id'] for r in rows}):
        choices=[i for i,r in enumerate(rows) if r['document_id']==did and r['primary_label']!='NON_FINANCIAL' and
            sum(x['document_id']==did and x['primary_label']==r['primary_label'] for x in rows)>1]
        queries.extend(choices[:2])
    relevant={rows[i]['clause_id']:[r['clause_id'] for j,r in enumerate(rows) if j!=i and
        r['document_id']==rows[i]['document_id'] and r['primary_label']==rows[i]['primary_label']] for i in queries}
    encoder=MiniLMEncoder(EngineConfig());start=time.perf_counter();vectors=encoder.encode(texts);embedding_seconds=time.perf_counter()-start
    q=vectors[queries];tfidf=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True)
    start=time.perf_counter();x=tfidf.fit_transform(texts);lexical_build=time.perf_counter()-start
    import faiss
    results={};all_rankings={}
    for method in ['lexical','numpy','faiss','hybrid']:
        timings=[];rankings={}
        for repeat in range(6):
            start=time.perf_counter()
            if method=='lexical':scores=(x[queries]@x.T).toarray()
            elif method=='numpy':scores=q@vectors.T
            elif method=='faiss':
                index=faiss.IndexFlatIP(vectors.shape[1]);index.add(vectors)
                distance,ids=index.search(q,len(rows));scores=np.empty_like(distance)
                for i in range(len(queries)):scores[i,ids[i]]=distance[i]
            else:
                semantic=q@vectors.T;lexical=(x[queries]@x.T).toarray();scores=np.zeros_like(semantic)
                # Rank within the identical allowed document pool, not across unrelated lenders.
                for i,source in enumerate(queries):
                    allowed=[j for j,r in enumerate(rows) if j!=source and r['document_id']==rows[source]['document_id']]
                    for matrix in [semantic,lexical]:
                        order=np.array(allowed)[np.argsort(-matrix[i,allowed],kind='stable')]
                        scores[i,order]+=1/(60+np.arange(1,len(order)+1))
            for i,source in enumerate(queries):
                allowed=[j for j,r in enumerate(rows) if j!=source and r['document_id']==rows[source]['document_id']]
                order=np.array(allowed)[np.argsort(-scores[i,allowed],kind='stable')]
                rankings[rows[source]['clause_id']]=[rows[int(j)]['clause_id'] for j in order[:5]]
            elapsed=time.perf_counter()-start
            if repeat:timings.append(elapsed)
        results[method]={'metrics':{str(k):retrieval_metrics(rankings,relevant,k,True) for k in [1,3,5]},
            'median_search_seconds':statistics.median(timings),'repeat_seconds':timings,
            'coverage':sum(bool(v) for v in rankings.values())/len(queries)}
        all_rankings[method]=rankings
    lookup={r['clause_id']:r for r in rows};review=[]
    for source in queries:
        a=rows[source]
        for b in rows:
            if b['document_id']!=a['document_id'] or b['clause_id']==a['clause_id']:continue
            review.append({'query_id':a['clause_id'],'candidate_id':b['clause_id'],'document_id':a['document_id'],
                'query_text':a['clause_text'],'candidate_text':b['clause_text'],'query_page':a['page_number'],
                'candidate_page':b['page_number'],'relevant':'','reviewer_id':'','review_status':'unverified'})
    write('data/research/blind_relevance_pool.csv',review)
    save_report({'cohort':'genuine text with machine topic-proxy relevance; not verified relevance',
        'queries':len(queries),'corpus':len(rows),'judgment_definition':'same ordered-keyword category within same document, excluding self',
        'weak_judgments':relevant,'methods':results,'rankings':all_rankings,'embedding_load_or_generation_seconds':embedding_seconds,
        'lexical_index_build_seconds':lexical_build,'timing':'precomputed vectors, one warmup + five measurements, same scoped pools',
        'human_verified_judgments':0,'default_changed':False,
        'limits':['Topic proxy can favour lexical retrieval and is not contradiction relevance ground truth.',
                  'No method is promoted based on these weak labels. Human full-pool review is prepared.']},'evaluation/reports/genuine_weak_retrieval.json')
    print(json.dumps({'queries':len(queries),'corpus':len(rows),'methods':results},indent=2))


if __name__=='__main__':main()
