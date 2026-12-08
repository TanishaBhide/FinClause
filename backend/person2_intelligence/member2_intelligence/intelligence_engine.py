"""Public orchestration API. Rule baseline and real ML mode are explicit."""
import logging
import time
from typing import Callable, Optional
from .config import EngineConfig
from .schemas import DocumentInput
from .keyword_classifier import KeywordClassifier
from .financial_rules import assess_pair
from .overlooked_conditions import attention, compare_kfs
from .semantic_retrieval import SemanticRetriever

log = logging.getLogger(__name__)


class ModelUnavailableError(RuntimeError):
    """Requested ML resources could not load; caller may explicitly choose rules mode."""


class FinancialIntelligenceEngine:
    def __init__(self, config: EngineConfig | None=None, *, mode: str='ml', classifier=None,
                 encoder=None, nli=None, backend: str='numpy') -> None:
        self.config = config or EngineConfig()
        if mode not in {'ml', 'rules'}:
            raise ValueError('mode must be ml or rules')
        self.mode = mode
        self.classifier = classifier or KeywordClassifier()
        if mode == 'ml':
            try:
                from .embeddings import MiniLMEncoder
                from .contradiction_detector import NLIPredictor
                self.encoder = encoder if encoder is not None else MiniLMEncoder(self.config)
                self.nli = nli if nli is not None else NLIPredictor(self.config)
            except (OSError, ImportError) as exc:
                raise ModelUnavailableError('ML model unavailable. Verify the pinned local models or explicitly select mode="rules".') from exc
            self.retriever = SemanticRetriever(self.encoder, backend, self.config.top_k, self.config.similarity_threshold)
        else:
            self.encoder = self.nli = self.retriever = None

    def analyze(self, document_data: dict, *, progress_callback: Optional[Callable[[str, float], None]] = None) -> dict:
        def notify(stage: str, progress: float) -> None:
            if progress_callback is not None:
                progress_callback(stage, progress)

        analysis_started = time.perf_counter()
        payload = DocumentInput.from_dict(document_data).to_dict()
        for doc in [payload]+([payload['kfs']] if payload.get('kfs') else []):
            for c in doc['clauses']:
                for key in ['context_before','context_after']:
                    if key in c and not isinstance(c[key],str):raise ValueError(f'{key} must be a string')
        warnings = []
        if self.classifier.method == 'keyword':
            warnings.append('Keyword baseline active: no trained financial classifier; classification confidence is null.')
        if 'synthetic' in getattr(self.classifier, 'metadata', {}).get('data_origins', []):
            warnings.append('Classifier trained on synthetic smoke fixtures only; not validated for genuine agreements.')
        if getattr(self.classifier,'metadata',{}).get('supervision')=='machine_weak':
            warnings.append('Weakly supervised classifier: trained on genuine text with machine labels; financial accuracy is unverified.')
        if self.mode == 'rules':
            warnings.append('Rule-only mode: no semantic embeddings or pretrained NLI executed.')
        def classified(doc):
            predictions = self.classifier.predict([c['text'] for c in doc['clauses']])
            return [{**c, **p, 'document_id': doc['document_id']} for c, p in zip(doc['clauses'], predictions)]
        stage_started = time.perf_counter()
        clauses = classified(payload)
        kfs = payload.get('kfs')
        kfs_clauses = classified(kfs) if kfs is not None else []
        classification_seconds = time.perf_counter() - stage_started
        notify('Clause classification complete', 0.52)
        out = []
        for clause in clauses:
            record = {**clause, 'original_text': clause['text'], 'entities': clause.get('entities', []),
                      'source_location': clause.get('source_location'), **attention(clause),
                      **compare_kfs(clause, kfs_clauses, self.retriever, kfs is not None)}
            out.append(record)
        financial = [c for c in clauses if c['category'] != 'NON_FINANCIAL']
        retrieval_started = time.perf_counter()
        if self.retriever:
            candidates = self.retriever.pairs(financial)
            # Negated charge statements can have low embedding similarity. Add bounded
            # topic candidates without claiming that they passed the semantic threshold.
            seen = {tuple(sorted([a['clause_id'], b['clause_id']])) for a,b,_ in candidates}
            for i,a in enumerate(financial):
                peers = [b for b in financial[i+1:] if b['category']==a['category']][:self.config.top_k]
                for b in peers:
                    key=tuple(sorted([a['clause_id'],b['clause_id']]))
                    if key not in seen:
                        seen.add(key);candidates.append((a,b,None))
        else:
            candidates = []
            for i, a in enumerate(financial):
                # Bounded category-only baseline, not falsely described as semantic retrieval.
                related = [b for b in financial[i + 1:] if a['category'] == b['category']][:self.config.top_k]
                candidates.extend((a, b, None) for b in related)
        candidates_before_cap = len(candidates)
        if self.config.max_nli_pairs and len(candidates) > self.config.max_nli_pairs:
            # Highest semantic similarity first; category-only pairs (no similarity) after them.
            candidates = sorted(candidates, key=lambda c: (c[2] is None, -(c[2] or 0.0)))[:self.config.max_nli_pairs]
        retrieval_seconds = time.perf_counter() - retrieval_started
        notify('Finding candidate financial clause pairs', 0.55)
        # NLI inputs are collected and scored in model-sized batches instead of one
        # tiny forward pass per candidate pair. Pair ordering and assessment rules
        # remain unchanged.
        nli_started = time.perf_counter()
        def nli_text(c):return '\n'.join(x for x in [c.get('context_before',''),c['text'],c.get('context_after','')] if x)
        nli_predictions = []
        nli_input_count = 0
        unique_nli_input_count = 0
        if self.nli:
            directed_inputs = []
            for a, b, _ in candidates:
                left, right = nli_text(a), nli_text(b)
                directed_inputs.extend(((left, right), (right, left)))
            nli_input_count = len(directed_inputs)
            unique_inputs = list(dict.fromkeys(directed_inputs))
            unique_nli_input_count = len(unique_inputs)
            inference_batch_size = max(1, self.config.batch_size * 2)
            batch_starts = list(range(0, len(unique_inputs), inference_batch_size))
            prediction_by_text_pair = {}
            for batch_number, start in enumerate(batch_starts, start=1):
                batch = unique_inputs[start:start + inference_batch_size]
                predictions = self.nli.predict_pairs(batch)
                prediction_by_text_pair.update(zip(batch, predictions))
                notify('Checking potential contradictions',
                       0.55 + 0.14 * batch_number / max(1, len(batch_starts)))
            nli_predictions = [prediction_by_text_pair[pair] for pair in directed_inputs]
        else:
            nli_predictions = [None] * (2 * len(candidates))
            notify('Rule-based conflict checks complete', 0.69)
        nli_seconds = time.perf_counter() - nli_started
        notify('Potential contradiction checks complete', 0.70)
        related, flagged = [], []
        for pair_index, (a, b, similarity) in enumerate(candidates):
            related.append({'clause_a_id': a['clause_id'], 'clause_b_id': b['clause_id'],
                            'document_id': payload['document_id'], 'similarity': similarity,
                            'retrieval_method': 'semantic' if similarity is not None else 'category_rules'})
            # Only explicitly supplied same-clause context is included. Never silently
            # attach a neighbouring clause with potentially different applicability.
            forward, reverse = (nli_predictions[pair_index * 2], nli_predictions[pair_index * 2 + 1]) if self.nli else (None, None)
            assessment, reason = assess_pair(a, b, forward, reverse, self.config.contradiction_threshold)
            if self.nli and (forward is None or reverse is None):
                assessment, reason = 'REQUIRES_REVIEW', 'NLI abstained because the pair exceeds the model token limit.'
            context_used=any(c.get(k) for c in [a,b] for k in ['context_before','context_after'])
            if context_used and assessment=='POSSIBLE_CONTRADICTION':
                assessment,reason='REQUIRES_REVIEW','Additional supplied context may qualify the apparent conflict; verify applicability.'
            if assessment not in {'POSSIBLE_CONTRADICTION', 'REQUIRES_REVIEW'}:
                continue
            flagged.append({'clause_a_id': a['clause_id'], 'clause_b_id': b['clause_id'],
                'clause_a_document_id': a['document_id'], 'clause_b_document_id': b['document_id'],
                'clause_a_page': a['page_number'], 'clause_b_page': b['page_number'],
                'clause_a_text': a['text'], 'clause_b_text': b['text'],
                'nli_forward': forward, 'nli_reverse': reverse, 'financial_assessment': assessment,
                'contradiction_confidence': None,
                'nli_contradiction_score': max([x['probabilities']['CONTRADICTION'] for x in [forward,reverse] if x],default=None),
                'confidence_kind':'uncalibrated_nli_softmax_only' if forward or reverse else 'unavailable',
                'context_evidence': {c['clause_id']:{k:c[k] for k in ['context_before','context_after'] if c.get(k)} for c in [a,b]} if context_used else {},
                'reason': reason, 'requires_human_review': True})
        self.last_timings = {'classification_seconds': classification_seconds,
                             'retrieval_seconds': retrieval_seconds, 'nli_seconds': nli_seconds,
                             'candidate_pair_count': len(candidates),
                             'candidate_pairs_before_cap': candidates_before_cap,
                             'nli_input_count': nli_input_count,
                             'unique_nli_input_count': unique_nli_input_count,
                             'total_intelligence_seconds': time.perf_counter() - analysis_started}
        if self.retriever and hasattr(self.retriever, 'last_timings'):
            self.last_timings.update(self.retriever.last_timings)
        self.last_timings['candidate_generation_seconds'] = max(0.0, retrieval_seconds -
            self.last_timings.get('embedding_seconds', 0.0) - self.last_timings.get('similarity_search_seconds', 0.0))
        return {'schema_version': '1.0', 'document_id': payload['document_id'],
                'classified_clauses': out, 'related_clauses': related, 'possible_contradictions': flagged,
                'summary': {'total_clauses': len(clauses), 'financial_clauses': len(financial),
                            'attention_flags': sum(c['attention_flag'] for c in out),
                            'possible_contradictions': len(flagged)},
                'provenance': {'mode': self.mode, 'config': self.config.to_dict(),
                               'classifier': {k:v for k,v in getattr(self.classifier, 'metadata', {'kind': 'keyword'}).items()
                                              if k not in {'training_canonical_texts','training_document_ids'}}}, 'warnings': warnings}
