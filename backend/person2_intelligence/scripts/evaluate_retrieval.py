"""Evaluate verified relevance judgments or clearly labelled synthetic fixtures."""
import argparse,json,time
from pathlib import Path
from member2_intelligence import EngineConfig
from member2_intelligence.embeddings import MiniLMEncoder
from member2_intelligence.semantic_retrieval import SemanticRetriever
from member2_intelligence.evaluation import retrieval_metrics,save_report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('dataset',type=Path)
    p.add_argument('--k',type=int,default=3);p.add_argument('--output',type=Path,default=Path('evaluation/reports/retrieval.json'))
    p.add_argument('--repeats',type=int,default=5)
    a=p.parse_args();data=json.loads(a.dataset.read_text(encoding='utf-8'))
    if data['annotation_status'] not in ['human_annotated','adjudicated','synthetic_fixture']:raise ValueError('Unverified judgments')
    if a.repeats<1:raise ValueError('repeats must be positive')
    encoder=MiniLMEncoder(EngineConfig());encoder.encode([c['text'] for c in data['clauses']])
    result={'data_origin':data['data_origin'],'k':a.k,'latency_scope':'warm cached embeddings plus index/search; median after one warmup','backends':{}}
    for backend in ['numpy','faiss']:
        import statistics
        r=SemanticRetriever(encoder,backend,a.k,0.);r.search(data['clauses'],data['clauses']);timings=[]
        for _ in range(a.repeats):
            start=time.perf_counter();found=r.search(data['clauses'],data['clauses']);timings.append(time.perf_counter()-start)
        rankings={x['clause_id']:[m['clause_id'] for m in x['matches']] for x in found}
        result['backends'][backend]={**retrieval_metrics(rankings,data['relevant'],a.k,include_hit_rate=True),
            'seconds':statistics.median(timings),'repeat_seconds':timings}
    save_report(result,a.output);print(a.output)


if __name__=='__main__':main()
