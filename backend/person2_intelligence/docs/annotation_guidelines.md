# Preliminary annotation guide

The genuine candidate CSVs in `data/annotated` now contain unlabelled source fragments and pairs.
Separate empty templates remain available. Review text/boundaries before assigning labels. Do not fill them with invented bank quotations or automated ground truth.

Primary labels:

- INTEREST_RATE: stated borrowing rate or calculation of interest.
- PROCESSING_FEE: fee for processing or originating the loan.
- LATE_PAYMENT_PENALTY: charge triggered by delay/default in payment.
- FORECLOSURE_PREPAYMENT_CHARGE: charge or waiver for early repayment/closure.
- ADDITIONAL_FEE: administrative, service or other charges outside the dedicated fee labels.
- REPAYMENT_CONDITION: installment schedules, payment methods or repayment requirements.
- VARIABLE_INTEREST_RATE: rate resets, benchmarks or lender powers to change rates.
- OTHER_FINANCIAL_OBLIGATION: financial liability not covered above.
- NON_FINANCIAL: no financial obligation, such as a governing-law statement.

Retain a clause's full conditions and exceptions. Choose the main obligation as primary and store
other relevant labels as a JSON array in `secondary_labels`. A clause about rate revision takes
VARIABLE_INTEREST_RATE as primary; an early-repayment fee takes FORECLOSURE_PREPAYMENT_CHARGE.
If the dominant obligation is unclear, mark `annotation_status=needs_review` and leave the primary
label blank pending adjudication. NON_FINANCIAL must not be used as an uncertainty label.

Use `data_origin=genuine`, `synthetic`, or `modified`. Use `annotation_status=unannotated`,
`needs_review`, `human_annotated`, or `adjudicated`; only a person can confer the latter two states.
Retain original source URLs and document IDs. Split assignment should be produced centrally after
duplicate checks, not chosen by individual annotators. Do not train on unreviewed labels.

For pairs, label textual NLI separately from financial assessment. Different fixed/floating regimes,
time periods, products, exceptions or calculation bases may reconcile apparent differences.
Record those facts in `applicability_context` and explain the decision in `annotation_reason`.
Use review status where context is insufficient. A second annotator and adjudication are needed
before reporting agreement statistics or treating difficult pairs as verified evaluation data.






## Current human work queue

1. Review `genuine_candidates.csv`: fix page joins, remove headers/form blanks, split compound
   passages without losing exceptions, and verify garbled characters against the local PDF.
2. Fill primary/secondary labels; record human_annotated only after actual review. Two independent
   annotation copies should be adjudicated; retain reviewer IDs and disagreement notes separately.
3. Review `genuine_pair_candidates.csv`: category-based candidates are not guaranteed related and
   have no automatic gold labels. Label NLI and financial assessment separately. Accepted assessment
   values are POSSIBLE_CONTRADICTION, REQUIRES_REVIEW, CONSISTENT_DIFFERENT_SCOPE and NO_CONFLICT_DETECTED.
4. Create separate relevance, attention and KFS judgments using the synthetic JSON schemas as
   formatting examples only. Genuine paired KFS evidence is still needed.
5. Validate, group/split and then train using README commands. Do not assign splits independently to
   clauses/pairs of the same document. Preserve parent IDs for any modified/synthetic source variants.
6. CUAD review answers require a justified mapping and a separate supplemental cohort; do not merge
   them automatically into the nine-label loan dataset. IDFC needs OCR/transcription by Person 1.
