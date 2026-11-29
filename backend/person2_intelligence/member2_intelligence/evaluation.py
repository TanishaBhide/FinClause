"""Measured reports with explicit cohort labels; no inferred research claims."""
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score


def classification_metrics(expected: list, predicted: list) -> dict:
    if not expected or len(expected) != len(predicted):
        raise ValueError('Expected nonempty, equally sized labels')
    labels = sorted(set(expected) | set(predicted))
    return {'accuracy': accuracy_score(expected, predicted),
            'classification_report': classification_report(expected, predicted, labels=labels, output_dict=True, zero_division=0),
            'labels': labels, 'confusion_matrix': confusion_matrix(expected, predicted, labels=labels).tolist()}


def save_report(report: dict, path: str | Path) -> None:
    import importlib.metadata
    from .config import EngineConfig
    report.setdefault('reproducibility', {'config': EngineConfig().to_dict(),
        'versions': {name: importlib.metadata.version(name) for name in
                     ['numpy','scikit-learn','sentence-transformers','transformers','torch','faiss-cpu']}})
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2),encoding='utf-8')


def plot_confusion(metrics: dict, path: str | Path) -> None:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay
    fig,ax=plt.subplots(figsize=(11,9))
    ConfusionMatrixDisplay(np.array(metrics['confusion_matrix']),display_labels=metrics['labels']).plot(ax=ax,xticks_rotation=90,colorbar=False)
    fig.tight_layout();Path(path).parent.mkdir(parents=True,exist_ok=True);fig.savefig(path,dpi=140);plt.close(fig)


def retrieval_metrics(rankings: dict, relevant: dict, k: int, include_hit_rate: bool=False) -> dict:
    if k < 1 or not relevant:
        raise ValueError('Need positive k and relevance judgments')
    values=[]
    for query, targets in relevant.items():
        targets=set(targets)
        if not targets:
            continue
        ranked=list(dict.fromkeys(rankings.get(query, [])))[:k]
        hits=sum(x in targets for x in ranked)
        rr=next((1/(i+1) for i,x in enumerate(ranked) if x in targets),0.)
        values.append((hits/k,hits/len(targets),rr))
    if not values:
        raise ValueError('No queries with positive judgments')
    means=np.mean(values,axis=0)
    result=dict(zip(['precision_at_k','recall_at_k','mrr_at_k'],map(float,means)))
    if include_hit_rate:result['hit_rate_at_k']=float(np.mean([rr>0 for _,_,rr in values]))
    return result


def calibration_metrics(expected: list[str], probabilities: list[list[float]], classes: list[str], bins: int=10) -> dict:
    """Multiclass Brier sum, NLL and equal-width top-label ECE; no fitting here."""
    from sklearn.metrics import log_loss
    p=np.asarray(probabilities,dtype=float)
    if not expected or bins<1 or p.shape!=(len(expected),len(classes)) or len(set(classes))!=len(classes):
        raise ValueError('Invalid probability dimensions, labels or bins')
    if not np.isfinite(p).all() or np.any(p<0) or not np.allclose(p.sum(axis=1),1):
        raise ValueError('Expected finite normalized probabilities')
    if not set(expected)<=set(classes):raise ValueError('Unknown target class')
    y=np.array([classes.index(x) for x in expected]);onehot=np.eye(len(classes))[y]
    confidence=p.max(axis=1);correct=p.argmax(axis=1)==y;ece=0.;details=[]
    for i in range(bins):
        mask=(confidence>=i/bins)&((confidence<(i+1)/bins) if i<bins-1 else confidence<=1)
        if mask.any():
            acc=float(correct[mask].mean());conf=float(confidence[mask].mean())
            ece+=mask.mean()*abs(acc-conf);details.append({'count':int(mask.sum()),'accuracy':acc,'confidence':conf})
    return {'multiclass_brier_sum':float(np.mean(np.sum((p-onehot)**2,axis=1))),
        'negative_log_likelihood':float(log_loss(y,p,labels=list(range(len(classes))))),
        'top_label_ece':float(ece),'bins':details,'rows':len(y)}


def binary_contradiction_metrics(expected: list[bool], predicted: list[bool]) -> dict:
    if not expected or len(expected)!=len(predicted):raise ValueError('Need equally sized nonempty targets')
    tp=sum(a and b for a,b in zip(expected,predicted));fp=sum(not a and b for a,b in zip(expected,predicted))
    fn=sum(a and not b for a,b in zip(expected,predicted));tn=sum(not a and not b for a,b in zip(expected,predicted))
    return {'precision':tp/(tp+fp) if tp+fp else 0.,'recall':tp/(tp+fn) if tp+fn else 0.,
        'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.,
        'false_positive_rate':fp/(fp+tn) if fp+tn else None,'tp':tp,'fp':fp,'fn':fn,'tn':tn}
