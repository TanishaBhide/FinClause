"""Document-grouped SVM selection, calibration, inference and persistence."""
import joblib
from pathlib import Path
from typing import Any
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold, GridSearchCV
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC


class SVMClassifier:
    def __init__(self, kind: str='tfidf', encoder: Any=None, threshold: float=.6, seed: int=42) -> None:
        if kind not in {'tfidf', 'minilm'}:
            raise ValueError('kind must be tfidf or minilm')
        if kind == 'minilm' and encoder is None:
            raise ValueError('MiniLM classifier requires an encoder')
        self.kind, self.encoder, self.threshold, self.seed = kind, encoder, threshold, seed
        self.method = kind + '_svm'
        self.model = None
        self.metadata = {}

    def fit(self, texts: list[str], labels: list[str], groups: list[str]) -> 'SVMClassifier':
        labels, groups = np.asarray(labels), np.asarray(groups)
        original_groups = sorted(set(map(str, groups)))
        from difflib import SequenceMatcher
        from .dataset_validator import canonical,near_duplicate
        parent={g:g for g in set(groups)}
        def root(g):
            while parent[g]!=g:
                parent[g]=parent[parent[g]];g=parent[g]
            return g
        for i,a in enumerate(texts):
            for j in range(i+1,len(texts)):
                if groups[i]!=groups[j] and near_duplicate(a,texts[j]):
                    parent[root(groups[j])]=root(groups[i])
        groups=np.asarray([root(g) for g in groups])
        if len(set(groups)) < 3 or len(set(labels)) < 2:
            raise ValueError('Need at least three training document groups and two classes')
        cv = list(GroupKFold(n_splits=min(3, len(set(groups)))).split(texts, labels, groups))
        classes = set(labels)
        cv_method='GroupKFold'
        if any(set(labels[a]) != classes or set(labels[b]) != classes for a,b in cv):
            # Only training labels determine fold feasibility, never test/validation scores.
            for seed in range(self.seed,self.seed+5):
                candidate=list(StratifiedGroupKFold(n_splits=3,shuffle=True,random_state=seed).split(texts,labels,groups))
                if all(set(labels[a])==classes and set(labels[b])==classes for a,b in candidate):
                    cv=candidate;cv_method=f'StratifiedGroupKFold(seed={seed})';break
        if any(set(labels[a]) != classes or set(labels[b]) != classes for a, b in cv):
            raise ValueError('Every training/calibration fold must contain every class; add annotated documents')
        x = np.asarray(texts, dtype=object) if self.kind == 'tfidf' else self.encoder.encode(list(texts))
        estimator = Pipeline([('tfidf', TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                              token_pattern=r'(?u)[+-]?\d[\d,]*(?:\.\d+)?(?:\s*%)?|\b\w+\b|[₹%]')),
                              ('svm', LinearSVC(class_weight='balanced', random_state=self.seed))]) if self.kind == 'tfidf' else LinearSVC(class_weight='balanced', random_state=self.seed)
        parameter = 'svm__C' if self.kind == 'tfidf' else 'C'
        search = GridSearchCV(estimator, {parameter: [.1, 1., 10.]}, cv=cv, scoring='f1_macro', n_jobs=1)
        search.fit(x, labels)
        self.model = CalibratedClassifierCV(search.best_estimator_, method='sigmoid', cv=cv, ensemble=True)
        self.model.fit(x, labels)
        self.metadata = {'kind': self.kind, 'seed': self.seed, 'training_rows': len(texts),
                         'training_document_ids': original_groups,
                         'training_canonical_texts': [canonical(t) for t in texts],
                         'document_groups': len(set(groups)), 'best_params': search.best_params_,
                         'grouped_selection_macro_f1': search.best_score_,
                         'classes': list(self.model.classes_), 'calibration': 'grouped sigmoid CV',
                         'cv_method':cv_method,'cv_fold_sizes':[(len(a),len(b)) for a,b in cv],
                         'encoder_identity': getattr(self.encoder, 'identity', None)}
        return self

    def assert_evaluation_independent(self, rows: list[dict]) -> None:
        """Reject leakage even when training and evaluation came from different CSV files."""
        from difflib import SequenceMatcher
        from .dataset_validator import canonical,near_duplicate
        if 'training_document_ids' not in self.metadata or 'training_canonical_texts' not in self.metadata:
            raise ValueError('Artifact lacks leakage provenance; retrain before research evaluation')
        training_ids=set(self.metadata['training_document_ids'])
        for row in rows:
            if row['document_id'] in training_ids:
                raise ValueError('Evaluation document was used to train this artifact')
            for text in self.metadata['training_canonical_texts']:
                if near_duplicate(row['clause_text'],text):
                    raise ValueError('Evaluation text duplicates or nearly duplicates artifact training text')

    def predict(self, texts: list[str]) -> list[dict]:
        if self.model is None:
            raise RuntimeError('Classifier is not fitted')
        if not texts:
            return []
        x = texts if self.kind == 'tfidf' else self.encoder.encode(texts)
        probabilities = self.model.predict_proba(x)
        return [{'category': str(self.model.classes_[p.argmax()]),
                 'classification_confidence': float(p.max()), 'low_confidence': bool(p.max() < self.threshold),
                 'classification_method': self.method, 'secondary_labels': []} for p in probabilities]

    def predict_one(self, text: str) -> dict:
        return self.predict([text])[0]

    def save(self, path: str | Path) -> None:
        joblib.dump({'model': self.model, 'metadata': self.metadata, 'threshold': self.threshold}, path)

    @classmethod
    def load(cls, path: str | Path, encoder: Any=None) -> 'SVMClassifier':
        # Only load trusted local artifacts: joblib uses pickle.
        saved = joblib.load(path)
        result = cls(saved['metadata']['kind'], encoder, saved['threshold'], saved['metadata']['seed'])
        if result.kind == 'minilm' and saved['metadata']['encoder_identity'] != encoder.identity:
            raise ValueError('Encoder configuration differs from training')
        result.model, result.metadata = saved['model'], saved['metadata']
        return result
