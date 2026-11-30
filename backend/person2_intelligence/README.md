# FinClause — Person 2 Financial Intelligence Engine

Functional modular implementation for structured English loan clauses: classification, semantic
retrieval, financial attention, optional KFS comparison, pretrained NLI and conservative financial
inconsistency assessment. This package does not implement PDF/OCR production extraction, UI or
explanation generation. See [completion report](docs/completion_report.md) for measured results.

**Implementation is functional; financial-domain research validation is not complete.** Genuine
clause/pair labels are pending human annotation. The default financial classifier is the explicit
keyword baseline. Included SVM artifacts were trained on synthetic development fixtures only.
Actual pretrained MiniLM and DeBERTa weights have been loaded and tested locally on CPU.

## Run

```powershell
# Run from the FinClause repository root. Existing environment is ready.
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m scripts.run_demo --mode rules --output evaluation/reports/demo_rules.json
.venv\Scripts\python -m scripts.run_demo --mode ml --backend faiss --output evaluation/reports/demo_ml.json
# Optional classifier artifact below is SYNTHETIC-SMOKE ONLY:
.venv\Scripts\python -m scripts.run_demo --mode ml --classifier models/smoke_minilm.joblib --output evaluation/reports/demo_smoke_classifier.json
```

Fresh installation on Python 3.10/3.11:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-lock.txt
.venv\Scripts\python -m pip install -e .
# Downloads public model weights, not agreement text:
.venv\Scripts\python -m scripts.verify_models --smoke-inference
```

On Windows, a short existing writable TEMP/TMP directory may be necessary if pip's temporary build
path exceeds the platform's path limit. Do not move a virtual environment; recreate it when moving
the project. Model cache paths are relative to the working directory unless an absolute cache path
is configured. Run the documented commands from this root. Model downloads are explicit; normal
analysis defaults to `local_files_only: true`.

## Python integration

```python
from member2_intelligence import EngineConfig, FinancialIntelligenceEngine
engine = FinancialIntelligenceEngine(EngineConfig(), mode="ml", backend="numpy")
results = engine.analyze(document_data)
```

For a genuinely trained classifier, load `SVMClassifier.load(path, engine.encoder)` and assign it to
`engine.classifier`, or inject a classifier at construction. Joblib files must come from trusted
sources. Keyword results have null confidence; calibrated SVM outputs have probability estimates.

See [integration](docs/integration_contract.md), [annotation guide](docs/annotation_guidelines.md),
[sources](docs/dataset_sources.md), [methodology](docs/research_methodology.md),
[architecture](docs/architecture.md) and [progress](docs/progress.md).

## Dataset and experiments

```powershell
.venv\Scripts\python -m scripts.collect_sources
.venv\Scripts\python -m scripts.prepare_dataset
.venv\Scripts\python -m scripts.prepare_supplementary
.venv\Scripts\python -m scripts.validate_dataset data/annotated/genuine_candidates.csv
.venv\Scripts\python -m scripts.validate_dataset data/annotated/genuine_pair_candidates.csv --pairs
# AFTER human annotation, produce document/duplicate-separated splits:
.venv\Scripts\python -m scripts.prepare_dataset --input data/annotated/reviewed.csv --split --output data/processed/split.csv
# Optional lender holdout: add --holdout-lenders to the preceding command.
.venv\Scripts\python -m scripts.train_classifier data/processed/split.csv --kind minilm --output models/genuine_minilm.joblib
```

Candidate CSVs contain extracted text fragments, not validated clause segmentation. Page-spanning
conditions, tables, garbled fonts and scan-only sources require manual correction or Person 1's
output. No machine-generated labels are described as human annotations. Raw lender documents and
derived extracts are local research copies; permission for redistribution has not been established.

Reproduce synthetic engineering comparisons:

```powershell
.venv\Scripts\python -m scripts.create_smoke_fixtures
.venv\Scripts\python -m scripts.train_classifier data/samples/synthetic_classification.csv --kind tfidf --output models/smoke_tfidf.joblib --allow-synthetic
.venv\Scripts\python -m scripts.train_classifier data/samples/synthetic_classification.csv --kind minilm --output models/smoke_minilm.joblib --allow-synthetic
.venv\Scripts\python -m scripts.evaluate_classifier data/samples/synthetic_classification.csv --tfidf models/smoke_tfidf.joblib --minilm models/smoke_minilm.joblib --allow-synthetic --output evaluation/reports/synthetic_classification.json
.venv\Scripts\python -m scripts.evaluate_retrieval data/samples/synthetic_retrieval.json --output evaluation/reports/synthetic_retrieval.json
.venv\Scripts\python -m scripts.evaluate_contradictions data/samples/synthetic_pairs.csv --output evaluation/reports/synthetic_contradictions.json
.venv\Scripts\python -m scripts.evaluate_attention data/samples/synthetic_attention.json --output evaluation/reports/synthetic_attention.json
# Separate original ContractNLI task; --limit-documents 0 processes the full split:
.venv\Scripts\python -m scripts.evaluate_contractnli --split dev --limit-documents 1
```

Reports include per-class precision/recall/F1, confusion matrices and cohort identity. Plots are
under `evaluation/plots`. Tiny synthetic or exploratory subset results must not be represented as
validated loan-contract accuracy. All flagged inconsistencies and disclosure mismatches require
human verification; neither illegality nor fraud is inferred.




## Final validation update — 2026-11-29

See [PERSON2_FINAL_REPORT.md](PERSON2_FINAL_REPORT.md) for current readiness, measurements and
remaining human tasks, and [human review guide](docs/human_review.md) for the 400-clause/200-pair queues.
The earlier completion report is a preserved historical snapshot.

```powershell
.venv\Scripts\python -m pytest -q --junitxml=evaluation/reports/final_tests.xml
.venv\Scripts\python -m scripts.run_demo --mode ml --backend faiss --output evaluation/reports/final_demo_ml.json
.venv\Scripts\python -m scripts.prepare_review
.venv\Scripts\python -m scripts.prepare_validation_queues
.venv\Scripts\python -m scripts.replay_financial_evaluation
.venv\Scripts\python -m scripts.evaluate_retrieval data/samples/synthetic_retrieval.json --output evaluation/reports/final_retrieval.json
.venv\Scripts\python -m scripts.write_final_report
.venv\Scripts\python -m scripts.package_results
```

`prepare_review` regenerates unverified queues; store human review copies separately. Preparation
reads expanded_candidates.csv, generated by prepare_dataset --output data/annotated/expanded_candidates.csv.
Model weights use the existing local cache. No new model downloads/installations are required in
this workspace. Pytest uses sys capture to avoid the observed Windows FAISS fd-capture DLL failure.

## Genuine-text research update — 2026-11-29

See [PERSON2_FINAL_COMPLETION_REPORT.md](PERSON2_FINAL_COMPLETION_REPORT.md) for current experiments and separate readiness verdicts.

One-command training/evaluation: `.venv\Scripts\python -m scripts.run_financial_research --mode weak`. For actual reviewed annotations use `--mode verified --dataset data/review/verified_clauses.csv`; frozen lender assignments remain enforced.

Weak artifacts are in models/weak. Blind review is in data/research/blind_test_review.csv; genuine source excerpts remain local. Run `python -m scripts.package_research_results` for the new distribution-safe ZIP. The older full local-handoff ZIP is not the distributable research package.
