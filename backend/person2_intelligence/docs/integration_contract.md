# Integration contract v1.0

`FinancialIntelligenceEngine(config, mode="ml", backend="numpy").analyze(payload)` is implemented.
The `rules` mode is available without pretrained weights. Optional classifier, encoder and NLI
objects may be injected for integration tests. Default classification is keyword-based until a
genuinely trained model is supplied. The CLI accepts `--classifier` for a trusted Joblib artifact.

Input: `document_id` and list `clauses`; each clause requires unique-within-document `clause_id`,
one-based positive integer `page_number` and nonblank `text`. Optional `entities` is a list of objects
with `type` and `value`. Optional heading, coordinates and other metadata are preserved. Empty clause
lists are accepted. Missing optional fields are handled without modifying original text.

Optional `kfs` uses its own document ID and clauses, and `associated_document_id` must equal the main
agreement ID. Empty KFS yields INSUFFICIENT_CONTEXT. Clause IDs may overlap across documents.

Output follows `schemas/output.schema.json`: classified_clauses, possible_contradictions, summary,
provenance, warnings, plus related_clauses. Classified records include category, secondary labels,
classification_method, confidence, low_confidence, original_text, entities, source_location,
attention reason, financial amounts, conditions, exceptions, kfs_available and kfs_matches.

Keyword confidence and low_confidence are null. SVM confidence is a grouped-calibrated probability
estimate, not a guarantee of accuracy. Synthetic-trained model usage produces a warning. Provenance
records the classifier cohort, pinned model configuration and execution mode.

KFS statuses: NOT_ASSESSED, INSUFFICIENT_CONTEXT, POSSIBLE_MATCH, POSSIBLE_MISMATCH. Semantic matching
requires category-compatible candidates; the rule baseline uses category matching alone and is less
discriminating. Neither status verifies applicability, legality or completeness of disclosures.

Flagged pairs preserve both original texts, document/clause IDs and pages, separate nli_forward and
nli_reverse labels/probabilities, financial_assessment and reason. NLI probabilities are uncalibrated
model softmax scores. Overlength NLI pairs abstain and require review. Final assessments are
POSSIBLE_CONTRADICTION or REQUIRES_REVIEW; consistently scoped/non-flagged pairs are omitted.
`summary.possible_contradictions` counts both types of flagged pair; inspect financial_assessment to
distinguish them. Every flag requires human review.

`related_clauses` lists candidate pairs and similarity (null for category fallback). Empty findings
mean no issue was detected, not that the agreement is free of inconsistencies. Source-coordinate
interpretation and source highlighting remain Person 1/Person 3 responsibilities.


## Final additive fields

Optional input context_before/context_after must be strings from the same clause's verified context.
They are retained and included in bidirectional NLI without truncation. Extra context makes an
otherwise strong financial conflict require review. No adjacent text is guessed automatically.
Output normalized_quantities retains original spans, decimal values, units, periods and bases.
KFS matches include original evidence text/page. contradiction_confidence is null; the separate
nli_contradiction_score is uncalibrated softmax evidence, not final financial confidence.
ML resource failures raise ModelUnavailableError; no silent switch to a different algorithm occurs.
CLI failures return JSON on stderr and exit 2. Existing schema version 1.0 remains compatible.
