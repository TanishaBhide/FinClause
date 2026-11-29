"""Build the final handoff from saved measurements; never fabricate missing evaluation."""
import csv,json,xml.etree.ElementTree as ET
from pathlib import Path


def read(name):return json.loads(Path('evaluation/reports',name+'.json').read_text(encoding='utf-8'))
def write(path,text):Path(path).write_text(text.strip()+'\n',encoding='utf-8')


def main():
    quality=read('dataset_quality');ready=read('genuine_validation_readiness')
    classification=read('final_classification');oldclass=read('synthetic_classification')
    retrieval=read('final_retrieval');contradictions=read('final_contradictions');attention=read('final_attention')
    nda=read('contractnli_dev');errors=read('contractnli_error_analysis');demo=read('final_demo_ml')
    tests=ET.parse('evaluation/reports/final_tests.xml').getroot()[0].attrib
    with open('data/manifests/documents.csv',encoding='utf-8',newline='') as f:docs=list(csv.DictReader(f))
    verified=[r for r in docs if r['verification_status'].startswith('verified')]
    assert len({r['sha256'] for r in verified})==len(verified)
    status={'verdict':'CONDITIONAL PASS','implementation':'functional; regression-tested',
        'genuine_classifier_training':'blocked: zero verified labels',
        'genuine_classification_metrics':None,'genuine_contradiction_metrics':None,
        'genuine_retrieval_metrics':None,'genuine_kfs_metrics':None,
        'weak_supervision':'suggestions only; no additional weak-trained model or ground-truth claim',
        'threshold_calibration':'gated tool implemented; default unchanged without verified validation data',
        'deberta_finetuning':'not performed: insufficient genuine labels',
        'external_benchmark':'frozen NDA dev baseline; no new full inference run'}
    write('evaluation/reports/genuine_evaluation_status.json',json.dumps(status,indent=2))
    write('evaluation/reports/classification_comparison.json',json.dumps({'previous_synthetic':oldclass,
        'current_synthetic':classification,'genuine':status},indent=2))
    lines=['# Person 2 final implementation and research validation','',
        'Updated 2026-11-29. **Overall readiness: CONDITIONAL PASS.** The engine is integration-ready for reviewed pilot use. Independently verified loan-domain research performance is still unavailable. No human verification was fabricated.',
        '', '## Completed features','',
        'Preserved the existing architecture, three classifiers, cached MiniLM, NumPy/FAISS retrieval, bidirectional DeBERTa, grouped calibration and CLI. Added lossless quality triage, weak-label review queues, a human-verification export gate, numerical/currency/percentage normalization, borrower-scope checks, explicit surrounding-context evidence, KFS source evidence, calibration metrics, Hit Rate@K, threshold-selection safeguards and typed missing-model errors.',
        '','## Dataset and annotation status','',
        f'- Verified lender documents: 11 → {len(verified)} unique PDF hashes. New sources: IndusInd personal-loan terms, RBL personal-loan/salary-OD agreement, Bajaj personal-loan agreement, Kotak MITC. These are not all standalone loan agreements. The 30–50-document target remains unmet.',
        f'- Original 1,103 clauses and 749 pairs preserved. Expanded candidates: {quality["input_rows"]}; cleaned candidates: {quality["cleaned_rows"]}; quarantined: {quality["quarantined_rows"]}. All retained texts match the originals exactly.',
        f'- Exact duplicates quarantined: {quality["quality_issue_counts"].get("exact_duplicate",0)}. Near-duplicate review candidates: {ready["near_duplicate_candidates"]}; they remain subject to document-union leakage prevention before splitting.',
        f'- Clause review queue: {quality["clause_queue"]} across all nine suggested categories and 14 text-bearing lenders. Pair review queue: {quality["pair_queue"]}; cleaned original/expanded pair pool: {quality["cleaned_pair_candidates"]}. Original pairs excluded because of endpoint quality: {quality["original_pairs_excluded_for_endpoint_quality"]}.',
        '- Human-verified financial labels: **zero**. Two existing SVM artifacts are synthetic-trained smoke models. No genuine-data classifier was trained. Rule suggestions have no probability; SVM suggestions have their own confidence fields and a synthetic-domain warning.',
        f'- Embedded KFS-template fragments: {ready["kfs_template_fragments"]}; no verified completed borrower agreement/KFS pairs. IDFC remains scanned and needs Person 1 OCR or manual transcription. No production extraction service was added.',
        '- CUAD (510 documents) and ContractNLI (607 documents) retain their original provenance and schemas. No CUAD-to-financial-label mapping was fabricated.',
        '', 'Suggested queue class counts (not verified class distribution): '+json.dumps(quality['suggested_class_distribution'])+'.',
        '', 'Quality flags can overlap: '+json.dumps(quality['quality_issue_counts'])+'. No replacement-character corruption was detected by this pass; that does not certify OCR or reading order. Compound pages and blank forms still need manual repair.',
        '', '## Previous versus updated measured results','',
        'Classification uses the same nine synthetic development test examples and unchanged trained artifacts. The examples have been used during development; these are engineering diagnostics, not independent financial accuracy.']
    for name,now in classification['models'].items():
        before=oldclass['models'][name]
        lines.append(f'- {name}: accuracy {before["accuracy"]:.4f} → {now["accuracy"]:.4f}; macro-F1 {before["classification_report"]["macro avg"]["f1-score"]:.4f} → {now["classification_report"]["macro avg"]["f1-score"]:.4f}; current weighted F1 {now["classification_report"]["weighted avg"]["f1-score"]:.4f}.')
        if 'calibration' in now:
            c=now['calibration'];lines.append(f'  Calibration diagnostic: multiclass Brier sum {c["multiclass_brier_sum"]:.4f}, NLL {c["negative_log_likelihood"]:.4f}, ECE {c["top_label_ece"]:.4f}. Nine cases are insufficient to validate calibration.')
    lines+=['','Full per-class precision, recall, F1, supports and confusion matrices are in `evaluation/reports/final_classification.json`; comparison with frozen results is in `classification_comparison.json`.']
    for backend,m in retrieval['backends'].items():
        lines.append(f'- Synthetic retrieval ({backend}, six queries): Precision@3 {m["precision_at_k"]:.4f}; Recall@3 {m["recall_at_k"]:.4f}; MRR@3 {m["mrr_at_k"]:.4f}; Hit Rate@3 {m["hit_rate_at_k"]:.4f}; median warm latency {m["seconds"]*1000:.2f} ms over five runs.')
    lines+=['The retrieval algorithms were retained. No verified genuine relevance judgments justify changing them. Latency covers cached embedding reads plus index/search on a tiny corpus; it is not a scaling benchmark.',
        '',f'- Eight synthetic pairs: rule and hybrid financial-assessment accuracy remain {contradictions["rule"]["accuracy"]:.4f} and {contradictions["hybrid"]["accuracy"]:.4f}. Saved DeBERTa scores were replayed; inference was not repeated. Standalone NLI accuracy remains {contradictions["nli_original_target"]["accuracy"]:.4f} against its separate NLI target.',
        f'- Four synthetic attention/KFS cases: attention accuracy {attention["attention"]["accuracy"]:.4f}; KFS status accuracy 1.0000 → {attention["kfs"]["accuracy"]:.4f}. The unchanged fixture expects POSSIBLE_MATCH for equal 2% rates when only one text states the calculation base. The revised conservative comparator returns INSUFFICIENT_CONTEXT. This is a recorded decline against the original fixture, not a claimed accuracy improvement. No genuine mismatch accuracy is available.',
        '', '## External contradiction benchmark and error analysis','',
        f'Frozen ContractNLI dev baseline: {nda["documents"]} NDA documents, {nda["hypotheses_evaluated"]} hypotheses; accuracy {nda["metrics"]["accuracy"]:.4f}, macro-F1 {nda["metrics"]["classification_report"]["macro avg"]["f1-score"]:.4f}, contradiction precision 0.2439, recall 0.2105. These figures are unchanged; financial-rule changes do not alter the standalone NDA benchmark.',
        f'Posthoc analysis inspected {len(errors["errors"])} errors without rerunning inference. Of 614 cases with gold evidence, 514 have any character overlap with a selected window. There are 82 errors without overlap and 261 despite overlap. This lenient diagnostic suggests both retrieval/context and inference failures; it does not isolate causal error rates. Examples include copy prohibitions with permission exceptions and broader definitions of confidential information. Gold evidence was used only for posthoc analysis.',
        'No confidence threshold was tuned on this dev benchmark or synthetic tests. The saved benchmark lacks per-window probability vectors. `calibrate_nli_threshold.py` accepts only genuine human-labelled validation scores, and rejects test/weak labels. It calibrates a raw NLI decision threshold, not final financial-assessment probability. Genuine financial validation remains a blocker.',
        '', '## Integration and tests','',
        f'- Tests: {tests["tests"]} executed, {tests["failures"]} failures, {tests["errors"]} errors, {tests["skipped"]} skipped. Original 48 tests retained. Compilation and dependency checks passed.',
        '- A failed test run exposed Windows FAISS DLL initialization under pytest fd capture. Standalone FAISS worked; `--capture=sys` passed the entire suite. The setting is now the pytest default. No dependency reinstall or FAISS fallback was used.',
        f'- Current ML/FAISS demo: {json.dumps(demo["summary"])}. Actual MiniLM and DeBERTa ran. Current and historical demo JSON pass the expanded, backward-compatible schema.',
        '- API stays `FinancialIntelligenceEngine(...).analyze(payload)`. Original IDs, text, page and locations are preserved. New optional normalized quantities, KFS text/page evidence and context evidence are additive.',
        '- Final `contradiction_confidence` is null because it is not calibrated. `nli_contradiction_score` is explicitly uncalibrated model evidence. Missing models raise `ModelUnavailableError`; malformed CLI input returns a structured error and exit code 2. Rules mode remains an explicit choice.',
        '', '## Files and deliverables','',
        '- Data: `data/annotated/expanded_candidates.csv`; `data/review/cleaned_candidates.csv`, `quarantined_candidates.csv`, `clause_review_queue.csv`, `pair_review_queue.csv`, `cleaned_pair_candidates.csv`, `near_duplicate_review.json`, `relevance_review_queue.csv`, `attention_review_queue.csv`, `kfs_evidence_review.csv`.',
        '- New source: `annotation_workflow.py`, `quantities.py`; scripts `prepare_review.py`, `prepare_validation_queues.py`, `analyze_saved_errors.py`, `calibrate_nli_threshold.py`, `replay_financial_evaluation.py`, `write_final_report.py`; tests `test_final_validation.py`.',
        '- Updated source: `financial_rules.py`, `overlooked_conditions.py`, `intelligence_engine.py`, `evaluation.py`, `collect_sources.py`, `run_demo.py`, `evaluate_classifier.py`, `evaluate_retrieval.py`, `evaluate_contradictions.py`, `validate_dataset.py`, `schemas/output.schema.json`, `pyproject.toml`.',
        '- Results: `evaluation/reports/final_*.json`, `final_tests.xml`, `contractnli_error_analysis.json`, `dataset_quality.json`, `genuine_evaluation_status.json`; corresponding confusion and comparison plots under `evaluation/plots`.',
        '- Guides: README, `docs/human_review.md`, integration-contract addendum and this report. All original benchmark reports remain available.',
        '', '## Exact human actions required','',
        '1. Open the 400-clause review queue. Check each source PDF, repair boundary/OCR issues in separately versioned candidates, choose verified primary/secondary labels and record reviewer IDs. Do not accept suggestions in bulk. Independently double-label and adjudicate disagreements.',
        '2. Review the 200 pairs: assign the five-way pair category, standard NLI label (or explicit insufficient-context abstention), financial assessment, applicability and evidence reason separately. Add reviewer identity. Do not map numerical differences automatically to contradiction.',
        '3. Exhaustively judge relevance within a locked evaluation corpus; a partial pool of proposed pairs cannot establish Recall@K. Complete attention judgments and pair actual complete KFSs to the same agreement/product/version.',
        '4. Merge near-duplicate document groups, hold out lenders/documents, freeze a test set, and collect additional class coverage where grouped folds cannot contain every class. Use training/validation only for tuning/calibration; evaluate all classifiers on the same untouched test set.',
        '5. Expand from 15 toward 30–50 legally accessible documents, resolve scanned material and source permissions, then train genuine TF-IDF/SVM and MiniLM/SVM artifacts and rerun the prepared evaluators.',
        '', '## Known limitations','',
        'Quality triage and numerical/scope reasoning remain heuristics. Written-out numbers, ambiguous currency symbols, fee bases, table reading order and long context are incompletely handled. Long NLI input abstains rather than truncates. KFS flags remain tentative and never become confirmed mismatches automatically. No KFS means NOT_ASSESSED. No fraud/legal-compliance conclusion is generated.',
        'No new genuine held-out metrics, genuine classifier or DeBERTa fine-tuning is claimed. Weak suggestions are not ground truth. The poor NDA contradiction recall is unresolved. Human annotation and complete paired evidence are the remaining essential dependencies.',
        'Raw lender PDFs and downloaded model weights are excluded from the handoff ZIP; they remain in the local workspace/cache. Derived excerpts remain local research material and should not be republished without permission. Source URLs, hashes, document types and failed attempts are retained in the manifests.']
    write('PERSON2_FINAL_REPORT.md','\n'.join(lines))
    # Small scientific comparison figure, not a new accuracy claim.
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,5));names=list(classification['models'])
    ax.bar(names,[classification['models'][n]['classification_report']['macro avg']['f1-score'] for n in names])
    ax.set(ylim=(0,1.05),ylabel='Macro-F1',title='Synthetic development diagnostics only (9 clauses)')
    fig.tight_layout();fig.savefig('evaluation/plots/final_classifier_comparison.png',dpi=140);plt.close(fig)
    guide='''# Human review and research gate

All supplied genuine rows are unverified. `label_status=machine_weak` means suggestions only.
`suggested_label` is the rule proposal and has no probability. `tfidf_suggested_label` and
`minilm_suggested_label` each have their own synthetic-model confidence. They are not calibrated
on genuine data. Review the highest `review_priority` first, while preserving lender/class coverage.

For clauses, use the existing nine categories in schemas/output.schema.json. Default-related
obligations usually map to OTHER_FINANCIAL_OBLIGATION; conditional obligations use the relevant
charge category plus a conditional tag/secondary label. Keep NON_FINANCIAL controls. Verify text,
source URL, document hash and page. Fill `verified_label`, `verified_secondary_labels` (a JSON list),
`reviewer_id`, `review_notes`; change
`review_status` to human_verified or adjudicated only after actual review. Blank/unverified/ambiguous
rows cannot pass the export gate. Corrections must create versioned candidates with parent IDs and
page/source evidence, rather than silently editing original text.

For pairs, `pair_category` is one of CONTRADICTION, ENTAILMENT_OR_CONSISTENCY, NEUTRAL_OR_UNRELATED,
CONDITIONAL_DIFFERENCE_OR_EXCEPTION, INSUFFICIENT_CONTEXT. Keep this separate from standard
`nli_label` (ENTAILMENT, NEUTRAL, CONTRADICTION) and `financial_assessment`
(POSSIBLE_CONTRADICTION, REQUIRES_REVIEW, CONSISTENT_DIFFERENT_SCOPE, NO_CONFLICT_DETECTED).
If NLI cannot be judged, leave it blank and add `nli_review_status=insufficient_context`; never
force an unknown relation to NEUTRAL. Populate applicability_context and annotation_reason with
the relevant exception, period, borrower category and calculation base. Keep both source pages.
Mark annotation_status human_annotated/adjudicated only after review; run the pair validator.
Retain reviewer identities in the exported file. Financial labels and NLI labels are evaluated
separately; there is no validated mapping from financial review flags to standard contradiction.

Have two independent reviewers work from separate copies and adjudicate disagreement. Report
agreement before adjudication. Freeze held-out lender/document groups before training and keep
near-duplicates in a single split. The priority queues are deliberately selected for review, so
they must not be advertised as a randomly sampled independent test population.

Relevance labels require a locked full candidate corpus and complete judgments for each query.
Use data/samples/synthetic_retrieval.json only as a formatting example; never reuse its labels
for genuine material. For attention/KFS, use the attention example schema with independently
verified labels. The embedded KFS evidence queue contains incomplete templates, not executed
borrower disclosures. Absence in a partial template is insufficient for a confirmed mismatch.

Run commands from the project root:

```powershell
.venv\\Scripts\\python -m scripts.prepare_review --reviewed data/review/reviewed_clauses.csv
.venv\\Scripts\\python -m scripts.prepare_dataset --input data/review/verified_clauses.csv --split --holdout-lenders --output data/review/verified_split.csv
.venv\\Scripts\\python -m scripts.train_classifier data/review/verified_split.csv --kind tfidf --output models/genuine_tfidf.joblib
.venv\\Scripts\\python -m scripts.train_classifier data/review/verified_split.csv --kind minilm --output models/genuine_minilm.joblib
.venv\\Scripts\\python -m scripts.evaluate_classifier data/review/verified_split.csv --tfidf models/genuine_tfidf.joblib --minilm models/genuine_minilm.joblib --output evaluation/reports/genuine_classification.json
.venv\\Scripts\\python -m scripts.validate_dataset data/review/verified_pairs.csv --pairs
.venv\\Scripts\\python -m scripts.evaluate_contradictions data/review/verified_test_pairs.csv --output evaluation/reports/genuine_contradictions.json
.venv\\Scripts\\python -m scripts.calibrate_nli_threshold data/review/verified_validation_scores.csv --output evaluation/reports/validation_threshold.json
```

The last command requires genuine, human-labelled validation rows with split, data_origin,
annotation_status, nli_label and contradiction_score columns. Scores must come from the pinned
model on those exact examples. It chooses a raw NLI threshold; it does not create a calibrated
financial-assessment probability. Do not supply test rows. The script does not change engine
configuration automatically; evaluate the selected setting once on a locked test cohort.
'''
    write('docs/human_review.md',guide)
    append='''

## Final validation update — 2026-11-29

See [PERSON2_FINAL_REPORT.md](PERSON2_FINAL_REPORT.md) for current readiness, measurements and
remaining human tasks, and [human review guide](docs/human_review.md) for the 400-clause/200-pair queues.
The earlier completion report is a preserved historical snapshot.

```powershell
.venv\\Scripts\\python -m pytest -q --junitxml=evaluation/reports/final_tests.xml
.venv\\Scripts\\python -m scripts.run_demo --mode ml --backend faiss --output evaluation/reports/final_demo_ml.json
.venv\\Scripts\\python -m scripts.prepare_review
.venv\\Scripts\\python -m scripts.prepare_validation_queues
.venv\\Scripts\\python -m scripts.replay_financial_evaluation
.venv\\Scripts\\python -m scripts.evaluate_retrieval data/samples/synthetic_retrieval.json --output evaluation/reports/final_retrieval.json
.venv\\Scripts\\python -m scripts.write_final_report
.venv\\Scripts\\python -m scripts.package_results
```

`prepare_review` regenerates unverified queues; store human review copies separately. Preparation
reads expanded_candidates.csv, generated by prepare_dataset --output data/annotated/expanded_candidates.csv.
Model weights use the existing local cache. No new model downloads/installations are required in
this workspace. Pytest uses sys capture to avoid the observed Windows FAISS fd-capture DLL failure.
'''
    readme=Path('README.md').read_text(encoding='utf-8').split('## Final validation update')[0]
    write('README.md',readme+append)
    write('docs/progress.md',f'# Progress — 2026-11-29\n\nReadiness: CONDITIONAL PASS. {tests["tests"]} tests, {tests["failures"]} failures.\n\nSee ../PERSON2_FINAL_REPORT.md for the current measured status. The 2026-11-25 report remains a baseline snapshot.\n\nCompleted: quality triage, 400-clause/200-pair review workflow, 15-source corpus, normalized financial rules, KFS evidence, error analysis, calibration/retrieval metrics and integration checks.\n\nBlocked on actual human verification: genuine training, independent held-out financial evaluation, relevance judgments and complete paired KFS evidence. Zero human labels were manufactured.')
    integration=Path('docs/integration_contract.md').read_text(encoding='utf-8').split('## Final additive fields')[0]
    write('docs/integration_contract.md',integration+'''\n## Final additive fields

Optional input context_before/context_after must be strings from the same clause's verified context.
They are retained and included in bidirectional NLI without truncation. Extra context makes an
otherwise strong financial conflict require review. No adjacent text is guessed automatically.
Output normalized_quantities retains original spans, decimal values, units, periods and bases.
KFS matches include original evidence text/page. contradiction_confidence is null; the separate
nli_contradiction_score is uncalibrated softmax evidence, not final financial confidence.
ML resource failures raise ModelUnavailableError; no silent switch to a different algorithm occurs.
CLI failures return JSON on stderr and exit 2. Existing schema version 1.0 remains compatible.
''')
    print('Wrote final report, review guide, readiness report, comparison plot and README updates')


if __name__=='__main__':main()
