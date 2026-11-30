# Person 2 final implementation and research validation

Updated 2026-11-29. **Overall readiness: CONDITIONAL PASS.** The engine is integration-ready for reviewed pilot use. Independently verified loan-domain research performance is still unavailable. No human verification was fabricated.

## Completed features

Preserved the existing architecture, three classifiers, cached MiniLM, NumPy/FAISS retrieval, bidirectional DeBERTa, grouped calibration and CLI. Added lossless quality triage, weak-label review queues, a human-verification export gate, numerical/currency/percentage normalization, borrower-scope checks, explicit surrounding-context evidence, KFS source evidence, calibration metrics, Hit Rate@K, threshold-selection safeguards and typed missing-model errors.

## Dataset and annotation status

- Verified lender documents: 11 → 15 unique PDF hashes. New sources: IndusInd personal-loan terms, RBL personal-loan/salary-OD agreement, Bajaj personal-loan agreement, Kotak MITC. These are not all standalone loan agreements. The 30–50-document target remains unmet.
- Original 1,103 clauses and 749 pairs preserved. Expanded candidates: 1439; cleaned candidates: 838; quarantined: 601. All retained texts match the originals exactly.
- Exact duplicates quarantined: 99. Near-duplicate review candidates: 79; they remain subject to document-union leakage prevention before splitting.
- Clause review queue: 400 across all nine suggested categories and 14 text-bearing lenders. Pair review queue: 200; cleaned original/expanded pair pool: 1964. Original pairs excluded because of endpoint quality: 317.
- Human-verified financial labels: **zero**. Two existing SVM artifacts are synthetic-trained smoke models. No genuine-data classifier was trained. Rule suggestions have no probability; SVM suggestions have their own confidence fields and a synthetic-domain warning.
- Embedded KFS-template fragments: 29; no verified completed borrower agreement/KFS pairs. IDFC remains scanned and needs Person 1 OCR or manual transcription. No production extraction service was added.
- CUAD (510 documents) and ContractNLI (607 documents) retain their original provenance and schemas. No CUAD-to-financial-label mapping was fabricated.

Suggested queue class counts (not verified class distribution): {"INTEREST_RATE": 62, "LATE_PAYMENT_PENALTY": 51, "OTHER_FINANCIAL_OBLIGATION": 46, "PROCESSING_FEE": 13, "NON_FINANCIAL": 65, "FORECLOSURE_PREPAYMENT_CHARGE": 41, "REPAYMENT_CONDITION": 53, "VARIABLE_INTEREST_RATE": 27, "ADDITIONAL_FEE": 42}.

Quality flags can overlap: {"incomplete_boundary": 91, "short_fragment": 166, "compound_page_requires_segmentation": 101, "possibly_irrelevant_or_header": 275, "continuation_requires_context": 3, "unfilled_form": 38, "exact_duplicate": 99}. No replacement-character corruption was detected by this pass; that does not certify OCR or reading order. Compound pages and blank forms still need manual repair.

## Previous versus updated measured results

Classification uses the same nine synthetic development test examples and unchanged trained artifacts. The examples have been used during development; these are engineering diagnostics, not independent financial accuracy.
- keyword: accuracy 0.5556 → 0.5556; macro-F1 0.4444 → 0.4444; current weighted F1 0.4444.
- tfidf: accuracy 0.7778 → 0.7778; macro-F1 0.7037 → 0.7037; current weighted F1 0.7037.
  Calibration diagnostic: multiclass Brier sum 0.6004, NLL 1.3266, ECE 0.5426. Nine cases are insufficient to validate calibration.
- minilm: accuracy 1.0000 → 1.0000; macro-F1 1.0000 → 1.0000; current weighted F1 1.0000.
  Calibration diagnostic: multiclass Brier sum 0.3208, NLL 0.7422, ECE 0.5119. Nine cases are insufficient to validate calibration.

Full per-class precision, recall, F1, supports and confusion matrices are in `evaluation/reports/final_classification.json`; comparison with frozen results is in `classification_comparison.json`.
- Synthetic retrieval (numpy, six queries): Precision@3 0.3333; Recall@3 1.0000; MRR@3 0.8889; Hit Rate@3 1.0000; median warm latency 46.25 ms over five runs.
- Synthetic retrieval (faiss, six queries): Precision@3 0.3333; Recall@3 1.0000; MRR@3 0.8889; Hit Rate@3 1.0000; median warm latency 29.50 ms over five runs.
The retrieval algorithms were retained. No verified genuine relevance judgments justify changing them. Latency covers cached embedding reads plus index/search on a tiny corpus; it is not a scaling benchmark.

- Eight synthetic pairs: rule and hybrid financial-assessment accuracy remain 1.0000 and 1.0000. Saved DeBERTa scores were replayed; inference was not repeated. Standalone NLI accuracy remains 0.7500 against its separate NLI target.
- Four synthetic attention/KFS cases: attention accuracy 1.0000; KFS status accuracy 1.0000 → 0.7500. The unchanged fixture expects POSSIBLE_MATCH for equal 2% rates when only one text states the calculation base. The revised conservative comparator returns INSUFFICIENT_CONTEXT. This is a recorded decline against the original fixture, not a claimed accuracy improvement. No genuine mismatch accuracy is available.

## External contradiction benchmark and error analysis

Frozen ContractNLI dev baseline: 61 NDA documents, 1037 hypotheses; accuracy 0.5824, macro-F1 0.4844, contradiction precision 0.2439, recall 0.2105. These figures are unchanged; financial-rule changes do not alter the standalone NDA benchmark.
Posthoc analysis inspected 433 errors without rerunning inference. Of 614 cases with gold evidence, 514 have any character overlap with a selected window. There are 82 errors without overlap and 261 despite overlap. This lenient diagnostic suggests both retrieval/context and inference failures; it does not isolate causal error rates. Examples include copy prohibitions with permission exceptions and broader definitions of confidential information. Gold evidence was used only for posthoc analysis.
No confidence threshold was tuned on this dev benchmark or synthetic tests. The saved benchmark lacks per-window probability vectors. `calibrate_nli_threshold.py` accepts only genuine human-labelled validation scores, and rejects test/weak labels. It calibrates a raw NLI decision threshold, not final financial-assessment probability. Genuine financial validation remains a blocker.

## Integration and tests

- Tests: 64 executed, 0 failures, 0 errors, 0 skipped. Original 48 tests retained. Compilation and dependency checks passed.
- A failed test run exposed Windows FAISS DLL initialization under pytest fd capture. Standalone FAISS worked; `--capture=sys` passed the entire suite. The setting is now the pytest default. No dependency reinstall or FAISS fallback was used.
- Current ML/FAISS demo: {"total_clauses": 4, "financial_clauses": 3, "attention_flags": 3, "possible_contradictions": 1}. Actual MiniLM and DeBERTa ran. Current and historical demo JSON pass the expanded, backward-compatible schema.
- API stays `FinancialIntelligenceEngine(...).analyze(payload)`. Original IDs, text, page and locations are preserved. New optional normalized quantities, KFS text/page evidence and context evidence are additive.
- Final `contradiction_confidence` is null because it is not calibrated. `nli_contradiction_score` is explicitly uncalibrated model evidence. Missing models raise `ModelUnavailableError`; malformed CLI input returns a structured error and exit code 2. Rules mode remains an explicit choice.

## Files and deliverables

- Data: `data/annotated/expanded_candidates.csv`; `data/review/cleaned_candidates.csv`, `quarantined_candidates.csv`, `clause_review_queue.csv`, `pair_review_queue.csv`, `cleaned_pair_candidates.csv`, `near_duplicate_review.json`, `relevance_review_queue.csv`, `attention_review_queue.csv`, `kfs_evidence_review.csv`.
- New source: `annotation_workflow.py`, `quantities.py`; scripts `prepare_review.py`, `prepare_validation_queues.py`, `analyze_saved_errors.py`, `calibrate_nli_threshold.py`, `replay_financial_evaluation.py`, `write_final_report.py`; tests `test_final_validation.py`.
- Updated source: `financial_rules.py`, `overlooked_conditions.py`, `intelligence_engine.py`, `evaluation.py`, `collect_sources.py`, `run_demo.py`, `evaluate_classifier.py`, `evaluate_retrieval.py`, `evaluate_contradictions.py`, `validate_dataset.py`, `schemas/output.schema.json`, `pyproject.toml`.
- Results: `evaluation/reports/final_*.json`, `final_tests.xml`, `contractnli_error_analysis.json`, `dataset_quality.json`, `genuine_evaluation_status.json`; corresponding confusion and comparison plots under `evaluation/plots`.
- Guides: README, `docs/human_review.md`, integration-contract addendum and this report. All original benchmark reports remain available.

## Exact human actions required

1. Open the 400-clause review queue. Check each source PDF, repair boundary/OCR issues in separately versioned candidates, choose verified primary/secondary labels and record reviewer IDs. Do not accept suggestions in bulk. Independently double-label and adjudicate disagreements.
2. Review the 200 pairs: assign the five-way pair category, standard NLI label (or explicit insufficient-context abstention), financial assessment, applicability and evidence reason separately. Add reviewer identity. Do not map numerical differences automatically to contradiction.
3. Exhaustively judge relevance within a locked evaluation corpus; a partial pool of proposed pairs cannot establish Recall@K. Complete attention judgments and pair actual complete KFSs to the same agreement/product/version.
4. Merge near-duplicate document groups, hold out lenders/documents, freeze a test set, and collect additional class coverage where grouped folds cannot contain every class. Use training/validation only for tuning/calibration; evaluate all classifiers on the same untouched test set.
5. Expand from 15 toward 30–50 legally accessible documents, resolve scanned material and source permissions, then train genuine TF-IDF/SVM and MiniLM/SVM artifacts and rerun the prepared evaluators.

## Known limitations

Quality triage and numerical/scope reasoning remain heuristics. Written-out numbers, ambiguous currency symbols, fee bases, table reading order and long context are incompletely handled. Long NLI input abstains rather than truncates. KFS flags remain tentative and never become confirmed mismatches automatically. No KFS means NOT_ASSESSED. No fraud/legal-compliance conclusion is generated.
No new genuine held-out metrics, genuine classifier or DeBERTa fine-tuning is claimed. Weak suggestions are not ground truth. The poor NDA contradiction recall is unresolved. Human annotation and complete paired evidence are the remaining essential dependencies.
Raw lender PDFs and downloaded model weights are excluded from the handoff ZIP; they remain in the local workspace/cache. Derived excerpts remain local research material and should not be republished without permission. Source URLs, hashes, document types and failed attempts are retained in the manifests.
