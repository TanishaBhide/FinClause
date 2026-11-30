"""Named TF-IDF baseline entry point."""
from .clause_classifier import SVMClassifier


class TfidfClassifier(SVMClassifier):
    def __init__(self, threshold=.6, seed=42):
        super().__init__('tfidf', threshold=threshold, seed=seed)

    @classmethod
    def load(cls, path, encoder=None):
        result=SVMClassifier.load(path)
        if result.kind!='tfidf':raise ValueError('Expected a TF-IDF artifact')
        return result
