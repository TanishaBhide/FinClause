"""Analyze structured Person 1 JSON and write Person 3-compatible JSON."""
import argparse
import json
import logging
from pathlib import Path
from member2_intelligence import EngineConfig, FinancialIntelligenceEngine


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=Path('data/samples/mock_with_kfs.json'))
    parser.add_argument('--output',type=Path,default=Path('evaluation/reports/demo_output.json'))
    parser.add_argument('--mode',choices=['rules','ml'],default='ml')
    parser.add_argument('--backend',choices=['numpy','faiss'],default='numpy')
    parser.add_argument('--classifier',type=Path)
    parser.add_argument('--config',type=Path,default=Path('configs/config.yaml'))
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    config=EngineConfig.from_yaml(args.config)
    payload=json.loads(args.input.read_text(encoding='utf-8'))
    from member2_intelligence.schemas import DocumentInput
    DocumentInput.from_dict(payload)
    engine=FinancialIntelligenceEngine(config,mode=args.mode,backend=args.backend)
    if args.classifier:
        from member2_intelligence.clause_classifier import SVMClassifier
        engine.classifier=SVMClassifier.load(args.classifier,engine.encoder)
    result=engine.analyze(payload)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))
    print(f'Output: {args.output}')


if __name__ == '__main__':
    try:main()
    except (ValueError,OSError,RuntimeError) as exc:
        import sys
        print(json.dumps({'error':type(exc).__name__,'message':str(exc)}),file=sys.stderr)
        sys.exit(2)
