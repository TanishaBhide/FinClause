# Research methodology and limitations

All smoke data is marked synthetic_fixture, not human annotation. Genuine loan candidates are
unannotated and cannot train classifiers by default. CUAD and original ContractNLI labels remain
separate from FinClause labels. Synthetic variants must inherit source-document groups when derived
from a genuine document; the current synthetic set was authored independently of bank documents.

Document split implementation unions near-duplicate documents (SequenceMatcher >= .92) and optionally
lenders before approximate 70/15/15 cluster assignment. Too few independent clusters is an error.
Large boilerplate clusters can make this split impossible; never relax it by leaking test text.
Class distributions must be checked after splitting. Training also merges near-duplicate document
groups before grouped C selection and probability calibration. Seed is 42. TF-IDF remains fold-local.

The synthetic set has 54 training clauses in six groups, nine validation clauses and nine test
clauses, spanning nine classes. Final training examples use varied wording instead of near-duplicate
template copies. The held-out synthetic set is tiny and has been used during development, so its
scores are engineering diagnostics only. Internal grouped CV scores are selection diagnostics.
Thresholds remain engineering defaults; genuine validation data is required for threshold tuning.

Classification reports include accuracy, macro/weighted F1 and per-class precision/recall/F1 plus
confusion matrices. Retrieval reports compare warm-cache NumPy and FAISS on six synthetic queries.
This single-run microbenchmark is insufficient for a scaling claim; NumPy remains the small-document
default. Retrieval judgments are supplied explicitly and self matches are excluded.

Eight synthetic pairs evaluate NLI separately from financial assessments. Reports retain both NLI
directions, rule-only and hybrid outcomes, conditional subsets, false positives and semantic labelled
pair coverage. End-to-end flag metrics include the engine's bounded category fallback. Pair coverage
is not relevance recall because the set includes an unrelated neutral pair. Overlength NLI returns
abstention; embedding chunk pooling never makes the NLI context window larger.

Attention/KFS smoke evaluation uses four synthetic clauses. No genuine KFS quality claim is supported.
The separate ContractNLI run uses the first dev document and all 17 original hypotheses. It retrieves
three overlapping 180-token windows without gold evidence, then aggregates NLI at a fixed .8 threshold.
Its 17 predictions are an exploratory compatibility experiment, not a full published benchmark.
Evidence-span identification is not evaluated. Full-split evaluation is supported by the CLI.

Known failures: primary-label classification loses multiple obligations; rules recognize only some
English phrasings; amount extraction does not fully normalize written numbers/currencies/calculation
bases; scope and dates are heuristics; unseen negations can be missed; KFS summaries may be incomplete;
long clauses may abstain; retrieval misses and keyword category errors can suppress candidates.
Zero detected contradictions is not evidence of consistency. All findings require human review.

Before research submission: independently annotate/adjudicate genuine clauses and pairs, measure
inter-annotator agreement, correct extraction, expand the document/lender corpus, lock held-out splits,
tune only on validation, retrain both SVMs, run full benchmarks and analyze false positives/negatives.
No fraud, illegality or regulatory violations are inferred by this implementation.

## Completed full development-split run

The same fixed method was also run on all 61 ContractNLI development documents (1037 hypotheses): accuracy 0.5824, macro-F1 0.4844. This is an NDA classification baseline, not financial-domain validation or a test-split result. The exploratory first document is included in this full run and is not independent evidence. See contractnli_dev.json and the corresponding confusion plot.
