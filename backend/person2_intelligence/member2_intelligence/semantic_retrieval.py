"""Normalized cosine/FAISS candidate retrieval with identity and scope safeguards."""
import numpy as np


class SemanticRetriever:
    def __init__(self, encoder, backend: str='numpy', top_k: int=5, threshold: float=.55) -> None:
        if backend not in {'numpy', 'faiss'}:
            raise ValueError('Unknown retrieval backend')
        self.encoder, self.backend, self.top_k, self.threshold = encoder, backend, top_k, threshold

    def search(self, queries: list[dict], corpus: list[dict], cross_document: bool=False,
               category_filter: bool=False) -> list[dict]:
        if not queries or not corpus:
            return []
        a, b = self.encoder.encode([q['text'] for q in queries]), self.encoder.encode([c['text'] for c in corpus])
        a = np.ascontiguousarray(a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12), dtype='float32')
        b = np.ascontiguousarray(b / np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-12), dtype='float32')
        if self.backend == 'faiss':
            import faiss
            index = faiss.IndexFlatIP(b.shape[1])
            index.add(b)
            distances, indices = index.search(a, len(corpus))
        else:
            scores = a @ b.T
            indices = np.argsort(-scores, axis=1, kind='stable')
            distances = np.take_along_axis(scores, indices, axis=1)
        results = []
        for q, ids, values in zip(queries, indices, distances):
            matches = []
            for i, score in zip(ids, values):
                c = corpus[int(i)]
                if (q['document_id'], q['clause_id']) == (c['document_id'], c['clause_id']):
                    continue
                if not cross_document and q['document_id'] != c['document_id']:
                    continue
                if category_filter and q.get('category') != c.get('category'):
                    continue
                if float(score) < self.threshold:
                    continue
                matches.append({'clause_id': c['clause_id'], 'document_id': c['document_id'],
                                'similarity': float(np.clip(score, -1, 1))})
                if len(matches) == self.top_k:
                    break
            results.append({'clause_id': q['clause_id'], 'document_id': q['document_id'], 'matches': matches})
        return results

    def pairs(self, clauses: list[dict]) -> list[tuple[dict, dict, float]]:
        seen, pairs = set(), []
        lookup = {(c['document_id'], c['clause_id']): c for c in clauses}
        for result in self.search(clauses, clauses):
            a = (result['document_id'], result['clause_id'])
            for match in result['matches']:
                b = (match['document_id'], match['clause_id'])
                key = tuple(sorted((a, b)))
                if key not in seen:
                    seen.add(key)
                    pairs.append((lookup[a], lookup[b], match['similarity']))
        return pairs
