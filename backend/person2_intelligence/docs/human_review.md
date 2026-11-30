# Human review and research gate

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
.venv\Scripts\python -m scripts.prepare_review --reviewed data/review/reviewed_clauses.csv
.venv\Scripts\python -m scripts.prepare_dataset --input data/review/verified_clauses.csv --split --holdout-lenders --output data/review/verified_split.csv
.venv\Scripts\python -m scripts.train_classifier data/review/verified_split.csv --kind tfidf --output models/genuine_tfidf.joblib
.venv\Scripts\python -m scripts.train_classifier data/review/verified_split.csv --kind minilm --output models/genuine_minilm.joblib
.venv\Scripts\python -m scripts.evaluate_classifier data/review/verified_split.csv --tfidf models/genuine_tfidf.joblib --minilm models/genuine_minilm.joblib --output evaluation/reports/genuine_classification.json
.venv\Scripts\python -m scripts.validate_dataset data/review/verified_pairs.csv --pairs
.venv\Scripts\python -m scripts.evaluate_contradictions data/review/verified_test_pairs.csv --output evaluation/reports/genuine_contradictions.json
.venv\Scripts\python -m scripts.calibrate_nli_threshold data/review/verified_validation_scores.csv --output evaluation/reports/validation_threshold.json
```

The last command requires genuine, human-labelled validation rows with split, data_origin,
annotation_status, nli_label and contradiction_score columns. Scores must come from the pinned
model on those exact examples. It chooses a raw NLI threshold; it does not create a calibrated
financial-assessment probability. Do not supply test rows. The script does not change engine
configuration automatically; evaluate the selected setting once on a locked test cohort.
