# Implemented architecture

`FinancialIntelligenceEngine` validates Person 1 JSON, classifies clauses, attaches financial
attention/KFS evidence, retrieves bounded within-document candidates, runs bidirectional DeBERTa
NLI, and applies financial rules. Person 3 receives the original text, IDs, pages, entities and source
coordinates with structured findings. Unknown upstream metadata is retained.

- `dataset_loader` / `dataset_validator`: annotation validation, document grouping, near-duplicate
  leakage checks, optional lender grouping and approximate 70/15/15 splits.
- `keyword_classifier`: ordered transparent baseline, no fabricated confidence.
- `clause_classifier` / `tfidf_classifier`: TF-IDF or MiniLM features, class-balanced LinearSVC,
  document/near-duplicate-grouped C selection and sigmoid calibration, trusted Joblib persistence.
- `embeddings`: pinned MiniLM, normalized embeddings, content-addressed disk cache and length-weighted
  token-chunk pooling for long clauses. Pooling can dilute an exception; original text remains intact.
- `semantic_retrieval`: NumPy cosine and FAISS inner-product backends, self exclusion, scope filtering,
  optional same-category filtering and unique candidate pairs. Cross-category retrieval is allowed.
- `overlooked_conditions`: category/rule attention and tentative KFS evidence matching. Amounts,
  conditional text, exceptions and original entities are preserved. No page-position hidden-charge rule.
- `contradiction_detector`: actual config-derived NLI label mapping, local CPU/GPU inference and
  overlength abstention. Both directions retain their own probabilities.
- `financial_rules`: separate financial decision, no-charge/positive-charge polarity, differing
  numerical amounts, fixed/floating/product scope, dates, conditions and exceptions.
- `evaluation`: machine-readable metrics, plots and cohort-labelled reports.

Rule mode never loads embeddings or NLI. ML mode loads each model once per engine. A requested model
load failure is an error, not a silent fallback. ML mode adds a bounded same-category candidate path
because negated charges may fail a semantic threshold; these candidates have null similarity and
`retrieval_method=category_rules`. No unrelated agreements are compared. KFS comparisons require an
explicit matching association ID and return evidence links rather than claiming regulatory violations.

SVM calibration folds include every class on both sides or training fails with an actionable error.
TF-IDF is fitted inside each fold. C selection/calibration reuse training folds, so internal CV scores
are model-selection diagnostics, not unbiased evaluation. Independent held-out documents remain
mandatory. Split grouping and duplicate checks are quadratic and intended for the initial corpus.
