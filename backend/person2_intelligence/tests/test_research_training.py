"""Research gates, cached-model isolation, retrieval and fixed cohort integrity."""
import csv,json
from pathlib import Path
from difflib import SequenceMatcher
import numpy as np
import pytest
from member2_intelligence.dataset_validator import validate_rows,near_duplicate,canonical
from member2_intelligence.research_retrieval import aggregate_nli,rank_windows


@pytest.mark.skipif(not Path('data/research/weak_labels.csv').exists(),reason='Local lender-text corpus excluded from distributable ZIP')
def test_weak_training_requires_separate_explicit_opt_in():
    with open('data/research/weak_labels.csv',encoding='utf-8',newline='') as f:row=next(csv.DictReader(f))
    with pytest.raises(ValueError):validate_rows([row],training=True)
    validate_rows([row],training=True,allow_weak=True)
    assert row['data_origin']=='genuine' and row['annotation_status']=='machine_weak'


@pytest.mark.parametrize('a,b',[
    ('Fee INR 1000 is payable.','fee INR 1000 is payable.'),
    ('A very short fee.','No unrelated information about a much longer contractual condition.'),
    ('Prepayment charge is 2% of the outstanding principal.','Prepayment charge is 3% of the outstanding principal.')])
def test_duplicate_upper_bound_preserves_decision(a,b):
    assert near_duplicate(a,b)==(SequenceMatcher(None,canonical(a),canonical(b)).ratio()>=.92)


@pytest.mark.skipif(not Path('data/research/blind_test_review.csv').exists(),reason='Local lender-text corpus excluded from distributable ZIP')
def test_blind_packet_hides_machine_predictions_and_lenders_do_not_leak():
    with open('data/research/blind_test_review.csv',encoding='utf-8',newline='') as f:blind=list(csv.DictReader(f))
    assert blind and all(not r['verified_label'] for r in blind)
    assert not {'primary_label','suggested_label','annotation_confidence','supporting_reason'}&blind[0].keys()
    with open('data/research/weak_labels.csv',encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    groups={}
    for r in rows:assert groups.setdefault(r['lender'],r['split'])==r['split']


def test_raw_nli_threshold_separate_from_neutral_and_abstention():
    output={'probabilities':{'CONTRADICTION':.7,'NEUTRAL':.2,'ENTAILMENT':.1}}
    assert aggregate_nli([output],.65)=='CONTRADICTION'
    assert aggregate_nli([output],.8)=='NEUTRAL'
    assert aggregate_nli([None])=='NEUTRAL'


def test_research_retrieval_ranking_and_invalid_method():
    class Encoder:
        def encode(self,texts):return np.array([[1.,0.] if 'fee' in t else [0.,1.] for t in texts])
    for method in ['lexical','semantic','hybrid']:
        assert rank_windows(['processing fee'],['processing fee applies','notices are sent'],Encoder(),method)[0,0]==0
    with pytest.raises(ValueError):rank_windows(['a'],['b'],Encoder(),'unknown')


def test_nli_local_snapshot_path_avoids_remote_tokenizer_probe(monkeypatch):
    from types import SimpleNamespace
    from member2_intelligence import EngineConfig
    from member2_intelligence import contradiction_detector as module
    import huggingface_hub
    calls=[]
    def snapshot(*args,**kwargs):
        assert kwargs['local_files_only'] is True
        return 'local-pinned-checkpoint'
    class Model:
        config=SimpleNamespace(id2label={0:'entailment',1:'neutral',2:'contradiction'})
        def to(self,device):return self
        def eval(self):return self
    def tokenizer(path,**kwargs):calls.append(path);return object()
    monkeypatch.setattr(huggingface_hub,'snapshot_download',snapshot)
    monkeypatch.setattr(module.AutoTokenizer,'from_pretrained',tokenizer)
    monkeypatch.setattr(module.AutoModelForSequenceClassification,'from_pretrained',lambda *args,**kwargs:Model())
    module.NLIPredictor(EngineConfig())
    assert calls==['local-pinned-checkpoint']
