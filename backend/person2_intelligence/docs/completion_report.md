# Completion report — 2026-11-25

The FinancialIntelligenceEngine is functional. Research validation on genuine loan clauses is pending.

## Implemented modules

Dataset acquisition/inspection, annotation preparation and validators; keyword, TF-IDF/SVM and MiniLM/SVM classification; grouped tuning/calibration and serialization; cached MiniLM embeddings; NumPy/FAISS retrieval; attention/KFS evidence; bidirectional DeBERTa NLI; contextual hybrid assessment; engine and CLI; classification/retrieval/NLI/attention evaluation and plots.

## Data and training

- 11 verified lender documents: agreement/booklet forms including a combined personal/business agreement, plus one application-terms document; 10 text PDFs and one scanned IDFC PDF.
- 1103 genuine unlabelled text candidates; 749 genuine unlabelled pair candidates.
- Zero human-annotated FinClause clauses/pairs. No genuine-trained classifier.
- CUAD: 510 original documents inspected; 1,424 supplemental review answers, no automatic FinClause mapping.
- ContractNLI: 607 original documents across train/dev/test; original schema preserved.
- Two calibrated SVM smoke artifacts saved: 54 synthetic training clauses, six groups, nine validation and nine test clauses.
- Pinned MiniLM and DeBERTa pretrained weights tested locally on CPU.

## Actual measured results

- Tests: 48 passed, 0 failures, 0 errors. Original 27 tests preserved.
- Source compilation and pip dependency checks passed. Demo outputs checked against JSON Schema.
- Synthetic classification (9 test clauses), keyword: accuracy 0.5556; macro-F1 0.4444.
- Synthetic classification (9 test clauses), tfidf: accuracy 0.7778; macro-F1 0.7037.
- Synthetic classification (9 test clauses), minilm: accuracy 1.0000; macro-F1 1.0000.
- Synthetic retrieval, numpy: Precision@3 0.3333, Recall@3 1.0000, MRR@3 0.8889; warm cached single-run time 0.0057s.
- Synthetic retrieval, faiss: Precision@3 0.3333, Recall@3 1.0000, MRR@3 0.8889; warm cached single-run time 0.0447s.
- Eight synthetic pairs, rule: accuracy 1.0000; macro-F1 1.0000. NLI and financial assessments are different targets.
- Eight synthetic pairs, hybrid: accuracy 1.0000; macro-F1 1.0000. NLI and financial assessments are different targets.
- Eight synthetic pairs, nli: accuracy 0.7500; macro-F1 0.5333. NLI and financial assessments are different targets.
- Four synthetic attention/KFS examples: attention accuracy 1.0000; KFS status accuracy 1.0000.
- Separate ContractNLI exploratory subset: 1 dev document, 17 hypotheses, accuracy 0.8235, macro-F1 0.8171.

These figures are smoke/exploratory results, not validated research performance. Full per-class results, configurations and confusion matrices are in evaluation/reports and evaluation/plots.

## End-to-end output

- ML mock demo: {'total_clauses': 4, 'financial_clauses': 3, 'attention_flags': 3, 'possible_contradictions': 1}. Uses keyword classification plus actual MiniLM/DeBERTa.
- `demo_smoke_classifier.json`: same pipeline with calibrated synthetic-trained MiniLM/SVM; confidence and synthetic-cohort warning included.
- `genuine_subset_output.json`: eight unlabelled Axis Finance clauses processed; three financial clauses, two attention flags and zero detected contradictions. No correctness claim is supported.
- `demo_ml.json` includes C002/C003 original pages 5/8, both NLI probability distributions, separate financial assessment, KFS matches/mismatches and source references.

## Commands


```powershell
# Run from the FinClause repository root. Existing environment is ready.
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m scripts.run_demo --mode rules --output evaluation/reports/demo_rules.json
.venv\Scripts\python -m scripts.run_demo --mode ml --backend faiss --output evaluation/reports/demo_ml.json
# Optional classifier artifact below is SYNTHETIC-SMOKE ONLY:
.venv\Scripts\python -m scripts.run_demo --mode ml --classifier models/smoke_minilm.joblib --output evaluation/reports/demo_smoke_classifier.json
```


## Remaining human work and limits

Review and label genuine clauses/pairs, correct extracted text and scanned sources, obtain actual paired KFS data, expand toward the 30–50 document research target, and perform independent held-out/lender evaluation. Multilabel training and NLI fine-tuning remain optional future experiments pending sufficient data.

Conditional reasoning and numerical normalization are conservative heuristics, not complete legal reasoning. Keyword errors, retrieval misses, truncated context abstentions and incomplete KFS inputs remain known limitations. Preserve copyright restrictions; no redistribution license was established for bank PDFs/excerpts.

## Full ContractNLI development-split classification benchmark

61 documents, 1037 hypotheses. Accuracy 0.5824; macro-F1 0.4844. This evaluates original NDA document/hypothesis labels with retrieved text windows, not loan-clause accuracy. Gold evidence was not used for predictions. Evidence-span identification remains unevaluated. See evaluation/reports/contractnli_dev.json for per-class metrics and predictions.

Contradiction precision 0.2439; recall 0.2105. The confusion matrix shows many entailments and contradictions classified as neutral. This establishes a measured baseline with substantial missed findings; it does not support deployment-level accuracy claims.
