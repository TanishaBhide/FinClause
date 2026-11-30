"""Train on verified training rows, or explicitly opted-in synthetic smoke data."""
import argparse
from collections import Counter
from pathlib import Path
from member2_intelligence import EngineConfig
from member2_intelligence.dataset_loader import load_dataset
from member2_intelligence.clause_classifier import SVMClassifier
from member2_intelligence.evaluation import save_report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset',type=Path)
    parser.add_argument('--kind',choices=['tfidf','minilm'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--allow-synthetic',action='store_true')
    args=parser.parse_args()
    rows=load_dataset(args.dataset,training=True,allow_synthetic=args.allow_synthetic)
    train=[r for r in rows if r['split']=='train']
    if not train: raise ValueError('No train split')
    encoder=None
    if args.kind=='minilm':
        from member2_intelligence.embeddings import MiniLMEncoder
        encoder=MiniLMEncoder(EngineConfig())
    model=SVMClassifier(args.kind,encoder).fit([r['clause_text'] for r in train],
        [r['primary_label'] for r in train],[r['document_id'] for r in train])
    model.metadata.update(data_origins=sorted({r['data_origin'] for r in train}),
                          class_distribution=dict(Counter(r['primary_label'] for r in train)),
                          research_validated=False,source_dataset=str(args.dataset))
    args.output.parent.mkdir(parents=True,exist_ok=True);model.save(args.output)
    save_report(model.metadata,args.output.with_suffix('.json'))
    print(f'Saved {args.kind} model; origins={model.metadata["data_origins"]}')


if __name__=='__main__': main()
