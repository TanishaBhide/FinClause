"""One command to train/reload/compare both SVMs on frozen genuine-text splits."""
import argparse,json,hashlib
from pathlib import Path
from collections import Counter
import torch
from scripts.prepare_review import read,write
from member2_intelligence.dataset_validator import validate_rows
from member2_intelligence import EngineConfig
from member2_intelligence.clause_classifier import SVMClassifier
from member2_intelligence.keyword_classifier import KeywordClassifier
from member2_intelligence.embeddings import MiniLMEncoder
from member2_intelligence.evaluation import classification_metrics,calibration_metrics,save_report,plot_confusion


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=['weak','verified'],required=True)
    p.add_argument('--dataset',type=Path);a=p.parse_args();torch.set_num_threads(4)
    source=a.dataset or Path('data/research/weak_labels.csv' if a.mode=='weak' else 'data/research/human_verified_labels.csv')
    rows=read(source)
    if not rows:raise ValueError('No eligible annotations; human review remains required')
    plan=json.loads(Path('data/research/split_manifest_v2.json').read_text())
    eligible={r['clause_id'] for r in read('data/research/weak_labels.csv')}
    for r in rows:
        if r['clause_id'] not in eligible:raise ValueError('Row is outside the frozen eligible cohort')
        r['split']=plan['document_assignments'][r['document_id']]
    validate_rows(rows,training=True,allow_weak=a.mode=='weak')
    status='machine_weak' if a.mode=='weak' else 'human_verified'
    if a.mode=='weak' and any(r['annotation_status']!='machine_weak' for r in rows):raise ValueError('Mixed supervision cohorts prohibited')
    if a.mode=='verified' and any(r['annotation_status'] not in {'human_annotated','adjudicated'} or not r.get('reviewer_id') for r in rows):raise ValueError('Human reviewer identity required')
    train=[r for r in rows if r['split']=='train'];test=[r for r in rows if r['split']=='test']
    if not train or not test:raise ValueError('Need both frozen training and held-out test annotations')
    models={'keyword':KeywordClassifier()};artifact_dir=Path('models')/a.mode;artifact_dir.mkdir(exist_ok=True)
    encoder=MiniLMEncoder(EngineConfig())
    for kind in ['tfidf','minilm']:
        model=SVMClassifier(kind,encoder if kind=='minilm' else None).fit([r['clause_text'] for r in train],
            [r['primary_label'] for r in train],[r['document_id'] for r in train])
        model.metadata.update(data_origins=['genuine'],supervision=status,annotation_statuses=sorted({r['annotation_status'] for r in train}),
            class_distribution=dict(Counter(r['primary_label'] for r in train)),training_lenders=sorted({r['lender'] for r in train}),
            source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),research_validated=False,
            label_teacher='ordered_keyword_teacher_v1' if a.mode=='weak' else None)
        path=artifact_dir/f'{kind}_svm.joblib';model.save(path)
        # Corpus text is kept within trusted artifacts for leakage checks, excluded from public metadata.
        save_report({k:v for k,v in model.metadata.items() if k!='training_canonical_texts'},path.with_suffix('.json'))
        models[kind]=SVMClassifier.load(path,encoder if kind=='minilm' else None)
        print(f'Trained and reloaded {kind}: {len(train)} genuine texts; supervision={status}',flush=True)
    expected=[r['primary_label'] for r in test];texts=[r['clause_text'] for r in test];details=[];reports={}
    for name,model in models.items():
        if isinstance(model,SVMClassifier):model.assert_evaluation_independent(test)
        predictions=model.predict(texts);labels=[r['category'] for r in predictions]
        metrics=classification_metrics(expected,labels)
        if isinstance(model,SVMClassifier):
            metrics['calibration']=calibration_metrics(expected,model.model.predict_proba(texts if name=='tfidf' else encoder.encode(texts)),list(model.model.classes_))
        metrics['lender_results']={lender:classification_metrics([expected[i] for i,r in enumerate(test) if r['lender']==lender],
            [labels[i] for i,r in enumerate(test) if r['lender']==lender]) for lender in sorted({r['lender'] for r in test})}
        reports[name]=metrics;plot_confusion(metrics,f'evaluation/plots/{a.mode}_genuine_text_{name}.png')
        details.extend({'model':name,'clause_id':r['clause_id'],'document_id':r['document_id'],'target':y,'prediction':pred['category'],
            'confidence':pred['classification_confidence']} for r,y,pred in zip(test,expected,predictions))
    report={'cohort':f'genuine text, {status} targets','source':str(source),'train_rows':len(train),'test_rows':len(test),
        'validation_rows':sum(r['split']=='validation' for r in rows),'split_manifest':'data/research/split_manifest_v2.json',
        'models':reports,'decisions':details,'human_verified_count':0 if a.mode=='weak' else len(rows),
        'confidence_intervals':{'status':'not reported','reason':'Only two held-out lender groups; clause-iid intervals would understate clustered uncertainty.'},
        'limits':['Weak target agreement is not real-world accuracy. Keyword teacher evaluated against itself is tautological.' if a.mode=='weak' else 'Independent reviewer process must be audited.',
                  'No global threshold tuning on held-out data. C grid 0.1/1/10 and grouped sigmoid calibration use training folds only.',
                  'Macro averages include classes present in targets or predictions; zero-support classes are not validated.']}
    save_report(report,f'evaluation/reports/{a.mode}_genuine_text_classification.json')
    write(f'data/research/{a.mode}_evaluation_decisions.csv',details)
    print(json.dumps({name:{'accuracy':m['accuracy'],'macro_f1':m['classification_report']['macro avg']['f1-score']} for name,m in reports.items()}))


if __name__=='__main__':main()
