"""Public orchestration API. Rule baseline and real ML mode are explicit."""
import logging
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

    def analyze(self, document_data: dict) -> dict:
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
        clauses = classified(payload)
        kfs = payload.get('kfs')
        kfs_clauses = classified(kfs) if kfs is not None else []
        out = []
        for clause in clauses:
            record = {**clause, 'original_text': clause['text'], 'entities': clause.get('entities', []),
                      'source_location': clause.get('source_location'), **attention(clause),
                      **compare_kfs(clause, kfs_clauses, self.retriever, kfs is not None)}
            out.append(record)
        financial = [c for c in clauses if c['category'] != 'NON_FINANCIAL']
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
        related, flagged = [], []
        for a, b, similarity in candidates:
            related.append({'clause_a_id': a['clause_id'], 'clause_b_id': b['clause_id'],
                            'document_id': payload['document_id'], 'similarity': similarity,
                            'retrieval_method': 'semantic' if similarity is not None else 'category_rules'})
            # Only explicitly supplied same-clause context is included. Never silently
            # attach a neighbouring clause with potentially different applicability.
            def nli_text(c):return '\n'.join(x for x in [c.get('context_before',''),c['text'],c.get('context_after','')] if x)
            forward, reverse = self.nli.predict_pairs([(nli_text(a), nli_text(b)), (nli_text(b), nli_text(a))]) if self.nli else (None, None)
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
        return {'schema_version': '1.0', 'document_id': payload['document_id'],
                'classified_clauses': out, 'related_clauses': related, 'possible_contradictions': flagged,
                'summary': {'total_clauses': len(clauses), 'financial_clauses': len(financial),
                            'attention_flags': sum(c['attention_flag'] for c in out),
                            'possible_contradictions': len(flagged)},
                'provenance': {'mode': self.mode, 'config': self.config.to_dict(),
                               'classifier': {k:v for k,v in getattr(self.classifier, 'metadata', {'kind': 'keyword'}).items()
                                              if k not in {'training_canonical_texts','training_document_ids'}}}, 'warnings': warnings}
