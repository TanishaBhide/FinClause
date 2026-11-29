# Person 2 final completion report

Updated 2026-11-29. Person 1/Person 3 integration is excluded from this report and all verdicts.

## Executive summary

Two calibrated classifiers are now trained on genuine loan-agreement text using machine-generated weak labels. Their held-out evaluation measures weak-label agreement, not independently verified financial accuracy. A separate, frozen NDA development/test experiment evaluates a larger-context lexical/semantic retrieval variant. Original baselines remain unchanged.
Human labels were not manufactured. The system is a functional standalone research prototype; full research completion remains blocked on independent annotation and complete paired KFS evidence.
The targeted NDA experiment was unsuccessful: matched test contradiction F1 declined from 0.2286 to 0.1622 and accuracy from 0.5221 to 0.5000. The candidate was not adopted as an engine default. No test-driven retuning was performed.

## Readiness verdicts

- technical implementation: **PASS** — 72 tests pass; model reloads and standalone genuine-text inference checked.
- genuine data model training: **CONDITIONAL PASS** — Both classifiers trained on real loan text; all targets are explicitly machine-generated weak labels.
- independent research validation: **FAIL** — Zero independently verified financial clause, pair or relevance labels; no completed verified KFS pairs.
- standalone person2 readiness: **CONDITIONAL PASS** — Research prototype and reproducible experiments ready; no validated financial accuracy or production-readiness claim.

## Responsibilities and completion

- Data quality/provenance: checked all 838 cleaned source rows against document identities, lender names, page bounds, URLs and 14 text-bearing PDF hashes; retained original text and neighboring source fragments for review.
- Annotation: separate weak-label, uncertain, empty verified-label and blind held-out files; existing 400-clause and 200-pair review queues preserved. Six-way financial research targets remain separate from standard three-way NLI.
- Classification: trained/reloaded TF-IDF/SVM and MiniLM/SVM, with limited grouped training-only C tuning, balanced class weights, sigmoid calibration and frozen lender-level splits.
- Contradiction: original full-dev NDA baseline preserved; targeted larger-window/rank-fusion experiment tuned on four dev documents and evaluated once on eight official-test documents. No financial threshold or engine default was changed based on NDA performance.
- Retrieval: lexical, MiniLM/NumPy, MiniLM/FAISS and hybrid comparison on the same genuine-text pools with weak relevance proxies; complete blind judgment pools prepared. Human relevance validation remains incomplete.
- Overlooked charges/KFS: conservative missing-context behavior retained and previous smoke decline investigated. No complete independently verified agreement/KFS cohort exists.
- Evaluation: synthetic, weakly supervised genuine-text and external NDA cohorts kept separate. Synthetic ablations and per-lender weak-label results saved. Human-verified financial evaluation and fine-tuning remain incomplete.
- Standalone testing: existing tests preserved; new annotation/weak-training gates, frozen-split checks, rank-fusion tests and local-only model-load regression added. No frontend, OCR/NER, simplification or integration work was added.

## Dataset sources and exact document names

- HDFC Bank: [Personal Loan Agreement](https://v.hdfc.bank.in/content/dam/hdfc-aem-microsites/common-pdfs/pdf/PL_Agreement.pdf) — ID `HDFC`, personal_loan_agreement, SHA-256 `d10df9ba6e30a3dacc4f59bb2621a2381fdbec692462df3416f60d5676489fa1`.
- Axis Finance: [Personal Loan Agreement](https://www.axisfinance.in/docs/default-source/form-centre/agreement/personal-loan-agreement/pl-loan-agreement-english-v290325.pdf) — ID `AXIS_FIN`, personal_loan_agreement, SHA-256 `09376534a760836df6088f610bcc9dccf5bfdb6b5a062b6297cd36c323293170`.
- Axis Bank: [Agreement for Personal Power Loan](https://www.axisbank.com/docs/default-source/default-document-library/personal-loan-agreement-form.pdf?sfvrsn=2) — ID `AXIS_BANK`, personal_loan_agreement, SHA-256 `93d9562e0e64bfe72df122f81be6f134219c6062da1b1dd5bf535d18c1047bc4`.
- AU Small Finance Bank: [Agreement for Personal Loan](https://www.au.bank.in/pdfs/au-forms/loan-agreements/personal-loan-agreement-personal-loan-agreementpdf.pdf) — ID `AU`, personal_loan_agreement, SHA-256 `50f929fb19f8f8364b6acf9df86e0f04efb5c696f545126bbe48514522e43c67`.
- Deutsche Bank India: [Agreement for Personal Loan](https://www.deutsche.bank.in/dam/india/pdf/PL-Agreement-Feb22-V10.pdf) — ID `DEUTSCHE`, personal_loan_agreement, SHA-256 `c4be2bc70439c99317374c8c73c3d7cee5a49a78ae08fe9318282d8c947a4cfd`.
- Bandhan Bank: [Personal Loan Agreement](https://bandhan.bank.in/sites/default/files/2026-11/Personal-Loan-Agreement-10112026.pdf) — ID `BANDHAN`, personal_loan_agreement, SHA-256 `13f07afb81a3bb8be9b492646525a45b5abbd0b39e908ad077920b9d187cfc98`.
- Tata Capital: [Personal Loan Application Terms and Conditions](https://www.tatacapital.com/content/dam/tata-capital/pdf/tcfsl/PL_App_Form_TC.pdf) — ID `TATA`, personal_loan_terms, SHA-256 `4c69a0e8b8d00050736dcbb034f2f6ae3870aa7d7785b92b3dd92dd0617fa215`.
- IDFC FIRST Bank: [Personal Loan Agreement Form](https://www.idfcfirst.bank.in/content/dam/idfcfirstbank/pdf/loans/Personal-Loan-Agreement-Form.pdf) — ID `IDFC`, personal_loan_agreement, SHA-256 `e86b9c9b59e13aa06c5b17e3a233b9122d6a32d4ff51d379b784bb6ca3313b93`.
- IndusInd Bank: [Terms and Conditions of Personal Loan](https://www.indusind.bank.in/content/dam/indusind-corporate/Other/Terms_and_Conditions_Of_Personal_Loan_March-24-Versionnew.pdf) — ID `INDUSIND`, personal_loan_terms, SHA-256 `0aa3a651816e51987218084d8ba710a72d366328f1b9318b265904e691c667ea`.
- Ujjivan Small Finance Bank: [Personal Loan Agreement](https://www.ujjivansfb.bank.in/assets/request_f6e4944044.pdf) — ID `UJJIVAN`, personal_loan_agreement, SHA-256 `c54d434099e53e3f65e5310992eedb77bf7bd2b9c87de8b3db43465c7bc7cca0`.
- SMFG India Credit: [Personal Loan/Business Loan Agreement with KFS](https://assets.smfgindiacredit.com/sites/default/files/PL-BL-Agreement-with-KFS-English.pdf?VersionId=Ud1FfKTYTZNWhN8DZhTbbRKSBbXKMk3W) — ID `SMFG`, personal_business_loan_agreement, SHA-256 `4236680958e2ac3003eb1dca56306910dce4147291efb2713798403779aad90f`.
- Shinhan Bank India: [Personal Loan Booklet](https://shinhanbankindia.bank.in/assets/forms/forms-2024/Personal_Loan_Booklet_V1.pdf) — ID `SHINHAN`, personal_loan_booklet, SHA-256 `76cf1f172833c84214c2c123e03f7694136e38492a995ee2698cedae82b655d7`.
- RBL Bank: [Personal Loan and Salary OD Agreement](https://webassets.rbl.bank.in/document/RETAIL%20LOANS/PIL%28Sal%29-SalOD-Loan-Agreement.pdf) — ID `RBL`, personal_loan_salary_overdraft_agreement, SHA-256 `468d3c549f9a289dd2db189e8f6063baa137cc0733903b45d71257064e37e199`.
- Bajaj Finance: [Personal Loan Agreement](https://cms-assets.bajajfinserv.in/is/content/bajajfinance/salaried-personal-loan-agreement-2pdf?fmt=pdf&scl=1) — ID `BAJAJ`, personal_loan_agreement, SHA-256 `4af711e146d26bf392917df50b68935b69134951a83a5cfb8fe5769ddea1f248`.
- Kotak Mahindra Bank: [Personal Loan Most Important Terms and Conditions](https://www.kotak.com/content/dam/Kotak/Customer-Service/Download-Forms/Personal-Banking/loans/personal_loan/pl-mitc-24oct.pdf) — ID `KOTAK_MITC`, personal_loan_mitc, SHA-256 `05cbe7a09a5a6435d0067f941e7f98dcd51bc9b99f4f14b611f68e55cbbd4840`.

These are 15 distinct lender documents, including terms/MITC/combined-product/booklet forms; one IDFC document is scanned. No new acquisitions were needed for this experiment. No quarantined text was repaired speculatively.

## Cohort, annotation and split statistics

- Original cleaned source pool: 838; experimental eligible pool: 794; near-duplicate component exclusions: 44. Exclusions remain local for review and original files remain unchanged.
- The first document-union allocation placed 603/838 rows in validation because common boilerplate linked seven lenders. Before fitting any classifier or examining model metrics, v2 retained one representative per near-duplicate clause component and froze new lender-separated splits. Both manifests remain available; v1 was not used for model evaluation.
- Weak labels: 794; uncertain/ambiguous weak rows: 619; independently verified financial labels: **0**; blind test-review rows: 47.
- Label teacher: existing ordered keyword rules. The prior 400-clause queue additionally retains suggestions from synthetic-trained TF-IDF/MiniLM classifiers. Rule labels have no probability and are never marked human-verified. Ambiguity and evidence reasons remain explicit.
- train: 666 clauses; lenders: AU Small Finance Bank, Axis Bank, Axis Finance, Bajaj Finance, Bandhan Bank, Deutsche Bank India, RBL Bank, SMFG India Credit, Shinhan Bank India, Ujjivan Small Finance Bank. Weak class counts: {"NON_FINANCIAL": 272, "LATE_PAYMENT_PENALTY": 52, "OTHER_FINANCIAL_OBLIGATION": 59, "INTEREST_RATE": 94, "FORECLOSURE_PREPAYMENT_CHARGE": 34, "REPAYMENT_CONDITION": 67, "VARIABLE_INTEREST_RATE": 32, "ADDITIONAL_FEE": 48, "PROCESSING_FEE": 8}.
- validation: 81 clauses; lenders: HDFC Bank, IndusInd Bank. Weak class counts: {"NON_FINANCIAL": 24, "INTEREST_RATE": 8, "VARIABLE_INTEREST_RATE": 3, "REPAYMENT_CONDITION": 11, "PROCESSING_FEE": 1, "FORECLOSURE_PREPAYMENT_CHARGE": 7, "OTHER_FINANCIAL_OBLIGATION": 10, "LATE_PAYMENT_PENALTY": 12, "ADDITIONAL_FEE": 5}.
- test: 47 clauses; lenders: Kotak Mahindra Bank, Tata Capital. Weak class counts: {"NON_FINANCIAL": 26, "OTHER_FINANCIAL_OBLIGATION": 3, "PROCESSING_FEE": 4, "INTEREST_RATE": 4, "REPAYMENT_CONDITION": 6, "ADDITIONAL_FEE": 2, "FORECLOSURE_PREPAYMENT_CHARGE": 2}.
The lender split is 10/2/2 groups (approximately 71/14/14%); row proportions differ because documents have unequal sizes. No samples were moved after fitting. The 47-clause test cohort lacks late-payment and variable-interest targets, so these categories have no held-out coverage. It consists of Tata application terms and Kotak MITC, limiting agreement-form generalization.

## Exact trained models and configurations

- `models/weak/tfidf_svm.joblib`: 666 genuine training clauses; supervision `machine_weak`; C selection {'svm__C': 1.0}; StratifiedGroupKFold(seed=43); calibration `grouped sigmoid CV`; seed 42; class_weight=balanced.
- `models/weak/minilm_svm.joblib`: 666 genuine training clauses; supervision `machine_weak`; C selection {'C': 1.0}; StratifiedGroupKFold(seed=43); calibration `grouped sigmoid CV`; seed 42; class_weight=balanced.
MiniLM is the existing pinned all-MiniLM-L6-v2 encoder; it was not trained from scratch. DeBERTa remains the existing pinned pretrained checkpoint. No new weights or dependencies were downloaded. Cached embeddings were reused. Validation/test text was not used to fit TF-IDF or calibrators. The separate validation cohort remains available for future verified-label threshold work.

## Classification results — keep cohorts separate

Historical synthetic development results (nine clauses, unchanged): keyword accuracy/macro-F1 0.5556/0.4444; TF-IDF/SVM 0.7778/0.7037; MiniLM/SVM 1.0000/1.0000. These cannot be compared as improvements over or declines from the new genuine-text cohort.

New weak-label evaluation: 47 clauses from two unseen lenders. **Keyword agreement is tautological because it generated the targets.**
- keyword: accuracy 1.0000; macro precision 1.0000; macro recall 1.0000; macro-F1 1.0000; weighted F1 1.0000.
- tfidf: accuracy 0.6596; macro precision 0.4669; macro recall 0.4119; macro-F1 0.4000; weighted F1 0.5894.
  Weak-target calibration: ECE 0.1552; multiclass Brier sum 0.4690; NLL 1.0647. This does not establish correctness-calibrated confidence on true labels.
- minilm: accuracy 0.7021; macro precision 0.6759; macro recall 0.3989; macro-F1 0.4697; weighted F1 0.7011.
  Weak-target calibration: ECE 0.1734; multiclass Brier sum 0.4566; NLL 1.0106. This does not establish correctness-calibrated confidence on true labels.
Per-class support/F1, confusion matrices, individual predictions and lender-specific results are saved. Macro averages include labels appearing in targets or predictions; missing-target classes remain unvalidated. Two held-out lender clusters are insufficient for useful cluster confidence intervals, and clause-IID intervals would misstate uncertainty.

## External contradiction experiment

Original full ContractNLI dev baseline remains: 61 documents, 1,037 hypotheses, accuracy 0.5824, macro-F1 0.4844, contradiction precision 0.2439, recall 0.2105. It was not rerun or overwritten.
Targeted pilot: four dev documents/68 hypotheses for threshold selection; 8 randomly selected official-test documents/136 hypotheses for final comparison. IDs and archive hash were frozen before tuning. Candidate thresholds were .5/.65/.8; selected threshold 0.65. The remaining 115 official-test documents remain untouched.
Experimental method: overlapping 320-token windows/stride 240, equal-weight reciprocal-rank fusion of lexical and MiniLM ranks (constant 60), top three windows, directional DeBERTa and a dev-selected non-neutral threshold. Baseline uses 180-token windows/stride 140, semantic top three and threshold .8. This experiment combines context/retrieval/threshold changes and does not isolate every contribution. Reverse entailment is not a valid document-to-hypothesis target, so the NDA experiment remains directional; the financial engine still supports bidirectional inference.
- Matched official-test baseline: accuracy 0.5221; macro-F1 0.4467; contradiction precision 0.1905, recall 0.2857, F1 0.2286, FPR 0.1393, FNR 0.7143.
- Matched official-test experimental: accuracy 0.5000; macro-F1 0.4249; contradiction precision 0.1304, recall 0.2143, F1 0.1622, FPR 0.1639, FNR 0.7857.
- Matched official-test same_method_default_threshold: accuracy 0.5000; macro-F1 0.4248; contradiction precision 0.1364, recall 0.2143, F1 0.1667, FPR 0.1557, FNR 0.7857.
Coverage 0.9632; abstention rate 0.0368. The document-bootstrap 95% intervals are in external_test_uncertainty.json; only eight clusters make them exploratory. These are NDA results, never loan-domain accuracy.

## Error analysis and retrieval comparison

Prior saved error analysis found 433 wrong dev predictions. Among 614 evidence-labelled examples, selected windows overlap evidence in 514 cases; 82 errors have no overlap and 261 occur despite overlap. The overlap diagnostic is lenient and not a causal error classification. The new window/fusion experiment targets missing context and retrieval, while threshold selection addresses overprediction of neutral. Financial numerical/scope errors still require genuine pair annotations.
Genuine-text retrieval uses 26 deterministic financial queries over 794 clauses, with the same within-document candidate pools. Relevant means “same keyword category” only as an explicit weak topic proxy. It is not independently verified relevance and can favour lexical signals.
- lexical: weak Precision@5 0.2077; Recall@5 0.1908; MRR@5 0.3538; Hit Rate@5 0.5769; median search 10.42 ms; coverage 1.0000.
- numpy: weak Precision@5 0.2154; Recall@5 0.2246; MRR@5 0.4212; Hit Rate@5 0.6154; median search 42.24 ms; coverage 1.0000.
- faiss: weak Precision@5 0.2154; Recall@5 0.2246; MRR@5 0.4212; Hit Rate@5 0.6154; median search 14.00 ms; coverage 1.0000.
- hybrid: weak Precision@5 0.2308; Recall@5 0.2531; MRR@5 0.3647; Hit Rate@5 0.6538; median search 56.20 ms; coverage 1.0000.
Full @1/@3/@5 results and five repeat timings are saved. Embedding generation/cache-read time 4.30s and lexical-index build time 0.32s are reported separately. NumPy/FAISS ranks agree on this pool. Hybrid gains Recall@5 but loses MRR; defaults were retained. A blind exhaustive candidate-pool review file is available.

## Ablation, KFS and reliability

- Eight synthetic financial pairs, full: financial-assessment accuracy 1.0000; review rate 0.5000.
- Eight synthetic financial pairs, without_numerical_normalization: financial-assessment accuracy 1.0000; review rate 0.5000.
- Eight synthetic financial pairs, without_rate_scope: financial-assessment accuracy 0.8750; review rate 0.5000.
- Eight synthetic financial pairs, without_reverse_nli: financial-assessment accuracy 1.0000; review rate 0.5000.
- Eight synthetic financial pairs, without_nli: financial-assessment accuracy 1.0000; review rate 0.5000.
The scope ablation removes fixed/floating-rate distinction, not every possible scope safeguard. Numerical/reverse-NLI removal leaves this tiny fixture score unchanged, so the fixture is insensitive to those contributions. Rule, hybrid and standalone-NLI-derived binary flags are also compared against the same synthetic financial target. The raw NLI and multiclass financial targets are otherwise kept separate. Genuine financial ablations and a clean context-only ablation remain unsupported without suitable verified labels.
KFS smoke accuracy remains 0.75 versus the old 1.00. The changed example has 2% in both texts, but only the KFS specifies the loan-amount base. INSUFFICIENT_CONTEXT is the intended conservative abstention; the old POSSIBLE_MATCH target was preserved. This is not presented as an accuracy improvement. No available KFS means NOT_ASSESSED; missing evidence is never a confirmed mismatch. Genuine KFS precision/recall/F1 remain unavailable; 29 embedded template fragments are review evidence, not complete independently verified paired records.
Confidence metrics on weak targets measure agreement with a teacher, not truth. Low-confidence cases remain flagged, final financial contradiction confidence remains null, and DeBERTa softmax scores remain explicitly uncalibrated.

## Automated checks and standalone demonstration

- 72 tests executed; 0 failures, 0 errors, 0 skipped. All original 64 tests remain. Compilation and pip check passed.
- Both new model artifacts were reloaded before evaluation; train/test near-duplicate independence was checked. The local-only DeBERTa loader now resolves the pinned cache snapshot first, preventing a tokenizer compatibility probe from attempting a network lookup.
- Standalone genuine-text demonstration: {"total_clauses": 8, "financial_clauses": 3, "attention_flags": 1, "possible_contradictions": 0}. It uses exact extracted Tata text and the weak MiniLM/SVM, real MiniLM/FAISS and real DeBERTa, with a weak-supervision warning. This is an inference demonstration, not accuracy validation.
- Current and historical input/output schema compatibility retained. No Person 1 or Person 3 integration was performed.

## Remaining human actions

1. Independently review the prediction-free `data/research/blind_test_review.csv` (47 clauses), without consulting machine suggestions. Use two reviewers and adjudication; retain reviewer IDs, original source references and the frozen lender assignments.
2. Review training/validation suggestions in `data/research/weak_labels.csv` and the existing 400-clause queue; fill verified labels in a separate copy. Only IDs in the frozen eligible weak_labels.csv cohort can enter the one-command experiment. Resolve 619 ambiguous cases and 44 near-duplicate exclusions where needed. Do not convert machine labels to human status in bulk.
3. Label 200 genuine pairs in `financial_pair_review.csv`, separately assigning standard NLI and the six-way financial research target. Supply missing surrounding context, difficult negatives and explicit insufficient-context judgments.
4. Judge the full blind relevance pool; supply complete applicable agreement/KFS pairs and attention judgments. Until then genuine retrieval, contradiction and KFS accuracy remain unknown.
5. Export verified labels through the existing verification gate, preserve v2 split assignments and run the one-command verified pipeline. Collect additional held-out lender/class coverage before a research claim; the current test cohort has only two lenders and seven target categories.

## Reproducible execution

Run from the FinClause root with the existing Python environment. Preparation commands regenerate machine-only files; keep human review copies separate. The external experiment resumes exact cached document scores instead of repeating unchanged inference.

```powershell
.venv\Scripts\python -m scripts.prepare_research_cohorts
.venv\Scripts\python -m scripts.run_financial_research --mode weak
# After actual reviewed export with reviewer_id and verified statuses:
.venv\Scripts\python -m scripts.run_financial_research --mode verified --dataset data/review/verified_clauses.csv
.venv\Scripts\python -m scripts.compare_genuine_retrieval
.venv\Scripts\python -m scripts.contractnli_targeted_experiment
.venv\Scripts\python -m scripts.summarize_research_uncertainty
.venv\Scripts\python -m scripts.research_ablations
.venv\Scripts\python -m pytest -q --junitxml=evaluation/reports/research_tests.xml
.venv\Scripts\python -m scripts.run_demo --input data/research/genuine_weak_demo_input.json --mode ml --backend faiss --classifier models/weak/minilm_svm.joblib --output evaluation/reports/genuine_weak_model_demo.json
.venv\Scripts\python -m scripts.write_research_completion
.venv\Scripts\python -m scripts.package_research_results
```

## Files created and modified

New: `scripts/prepare_research_cohorts.py`, `run_financial_research.py`, `contractnli_targeted_experiment.py`, `compare_genuine_retrieval.py`, `research_ablations.py`, `summarize_research_uncertainty.py`, `write_research_completion.py`, `package_research_results.py`; `member2_intelligence/research_retrieval.py`; `tests/test_research_training.py`; `data/research/`; `models/weak/`; research reports and plots; this report.
Modified: `dataset_validator.py` (explicit weak opt-in and equivalent faster duplicate checks), `clause_classifier.py` (training-only class-covering grouped calibration fallback), `contradiction_detector.py` (pinned offline path), `intelligence_engine.py` (weak-model warning), README and progress documentation. Original datasets, synthetic model artifacts and benchmark reports remain.

## Packaging and limitations

The new distributable ZIP excludes lender PDFs, lender excerpt datasets, text-bearing local demos, downloaded pretrained weights and environments. Synthetic fixtures, permitted benchmark results, source manifests and trained model copies are included. Local review files remain accessible in the workspace. Distributed model copies omit full training-text provenance and support inference; research leakage checks require the untouched local models/corpus. No copyrighted lender documents are republished.
No human-verified genuine financial model accuracy, calibrated financial risk probability, complete KFS mismatch accuracy or full official-test NDA result is claimed. The prototype still relies on heuristic scope/quantity handling and requires review. Independent financial research validation is the essential outstanding dependency.
