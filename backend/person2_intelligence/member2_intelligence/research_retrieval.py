"""Opt-in lexical/semantic rank fusion for controlled research comparisons."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


def rank_windows(queries: list[str], windows: list[str], encoder, method: str='hybrid') -> np.ndarray:
    if method not in {'lexical','semantic','hybrid'}:raise ValueError('Unknown retrieval method')
    vectorizer=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,token_pattern=r'(?u)\b\w+\b')
    corpus=vectorizer.fit_transform(windows)
    lexical=(vectorizer.transform(queries)@corpus.T).toarray()
    lex_order=np.argsort(-lexical,axis=1,kind='stable')
    if method=='lexical':return lex_order
    semantic=encoder.encode(queries)@encoder.encode(windows).T
    sem_order=np.argsort(-semantic,axis=1,kind='stable')
    if method=='semantic':return sem_order
    scores=np.zeros_like(semantic)
    for order in [lex_order,sem_order]:
        for i,row in enumerate(order):scores[i,row]+=1/(60+np.arange(1,len(row)+1))
    return np.argsort(-scores,axis=1,kind='stable')


def aggregate_nli(outputs: list[dict | None], threshold: float=.8) -> str:
    choices=[(p,label) for out in outputs if out for label,p in out['probabilities'].items() if label!='NEUTRAL']
    score,label=max(choices,default=(0.,'NEUTRAL'))
    return label if score>=threshold else 'NEUTRAL'
