# Verified checkpoint choices

Verified against official Hugging Face model cards and configuration on 2026-11-25.
Machine-readable resolved revisions and runtime check status are in `data/manifests/models.json`
when the verification command succeeds.

- [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2):
  Apache-2.0, 384-dimensional sentence embeddings. Its Sentence Transformers configuration controls
  sequence truncation; the underlying BERT maximum position count is not the effective encoder limit.
- [MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli](https://huggingface.co/MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli):
  MIT; trained on MNLI, FEVER-NLI and ANLI. The published config uses
  `DebertaV2ForSequenceClassification` for DeBERTa v3. Its mapping is 0 entailment, 1 neutral,
  2 contradiction. Runtime code must read the mapping, not depend on these numeric positions.

These are general-language models, not validated Indian loan-contract models. Their availability and
licenses do not imply adequate accuracy. Local inference avoids sending loan text to an external API.
The metadata verifier resolves immutable revisions; configuration should use those revisions for
reproducible experiments. A dependency lock records installed versions, not model weights.




Both pinned checkpoints have now passed actual CPU inference. See models.json: weights_tested is true for both. This is a compatibility check, not domain validation.
