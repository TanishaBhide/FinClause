"""Compare classification baselines on a fixed labelled cohort."""
import argparse
from pathlib import Path
from member2_intelligence import EngineConfig
from member2_intelligence.dataset_loader import load_dataset
from member2_intelligence.keyword_classifier import KeywordClassifier
from member2_intelligence.clause_classifier import SVMClassifier
from member2_intelligence.evaluation import classification_metrics, calibration_metrics, save_report, plot_confusion


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path);p.add_argument('--tfidf',type=Path);p.add_argument('--minilm',type=Path)
    p.add_argument('--split',choices=['validation','test'],default='test');p.add_argument('--allow-synthetic',action='store_true')
    p.add_argument('--output',type=Path,default=Path('evaluation/reports/classification.json'))
    a=p.parse_args();rows=load_dataset(a.dataset,True,a.allow_synthetic);rows=[r for r in rows if r['split']==a.split]
    if len({r['data_origin'] for r in rows})>1:raise ValueError('Evaluate genuine, modified and synthetic cohorts separately')
    models={'keyword':KeywordClassifier()}
    if a.tfidf: models['tfidf']=SVMClassifier.load(a.tfidf)
    if a.minilm:
        from member2_intelligence.embeddings import MiniLMEncoder
        models['minilm']=SVMClassifier.load(a.minilm,MiniLMEncoder(EngineConfig()))
    result={'data_origins':sorted({r['data_origin'] for r in rows}),'split':a.split,'rows':len(rows),'models':{}}
    for name,model in models.items():
        if isinstance(model,SVMClassifier):model.assert_evaluation_independent(rows)
        predictions=model.predict([r['clause_text'] for r in rows])
        metrics=classification_metrics([r['primary_label'] for r in rows],[x['category'] for x in predictions])
        if isinstance(model,SVMClassifier):
            texts=[r['clause_text'] for r in rows]
            x=texts if model.kind=='tfidf' else model.encoder.encode(texts)
            metrics['calibration']=calibration_metrics([r['primary_label'] for r in rows],model.model.predict_proba(x),list(model.model.classes_))
        result['models'][name]=metrics
        plot_confusion(metrics,a.output.parent.parent/'plots'/f'{a.output.stem}_{name}.png')
    save_report(result,a.output);print(a.output)


if __name__=='__main__': main()
