"""Focused tests for leakage, scope, calibration, retrieval and end-to-end contracts."""
import copy,json
from pathlib import Path
import numpy as np
import pytest
from member2_intelligence import FinancialIntelligenceEngine
from member2_intelligence.keyword_classifier import KeywordClassifier
from member2_intelligence.financial_rules import assess_pair
from member2_intelligence.overlooked_conditions import compare_kfs
from member2_intelligence.semantic_retrieval import SemanticRetriever
from member2_intelligence.dataset_loader import load_dataset
from member2_intelligence.dataset_validator import validate_rows,grouped_split
from member2_intelligence.clause_classifier import SVMClassifier
from member2_intelligence.evaluation import retrieval_metrics

ROOT=Path(__file__).resolve().parents[1]


def test_rule_demo_output_schema():
    import jsonschema
    payload=json.loads((ROOT/'data/samples/mock_with_kfs.json').read_text())
    result=FinancialIntelligenceEngine(mode='rules').analyze(payload)
    jsonschema.validate(result,json.loads((ROOT/'schemas/output.schema.json').read_text()))
    assert result['summary']['total_clauses']==4
    assert any(p['financial_assessment']=='POSSIBLE_CONTRADICTION' for p in result['possible_contradictions'])
    assert result['classified_clauses'][0]['source_location']==payload['clauses'][0]['source_location']
    assert result['classified_clauses'][0]['classification_confidence'] is None


def test_scope_exception_not_contradiction():
    payload=json.loads((ROOT/'data/samples/mock_exceptions.json').read_text())
    assert not FinancialIntelligenceEngine(mode='rules').analyze(payload)['possible_contradictions']


@pytest.mark.parametrize('a,b',[
 ('No prepayment fee applies after twelve months.','A prepayment fee of 4% applies before twelve months.'),
 ('A processing fee of 2% applies.','A processing fee of 3% applies.')])
def test_ambiguous_conditions_abstain(a,b):
    classifier=KeywordClassifier()
    assert assess_pair({'text':a,**classifier.predict_one(a)},{'text':b,**classifier.predict_one(b)})[0]=='REQUIRES_REVIEW'


def test_empty_kfs_not_mismatch():
    c={'text':'Fee is payable.','category':'ADDITIONAL_FEE'}
    assert compare_kfs(c,[],available=True)['disclosure_status']=='INSUFFICIENT_CONTEXT'
    assert compare_kfs(c,[],available=False)['disclosure_status']=='NOT_ASSESSED'


def test_kfs_different_applicability_not_match():
    a={'document_id':'D','clause_id':'A','text':'A fee of 2% applies after twelve months.','category':'ADDITIONAL_FEE'}
    b={'document_id':'K','clause_id':'B','text':'A fee of 2% applies before twelve months.','category':'ADDITIONAL_FEE'}
    assert compare_kfs(a,[b],available=True)['disclosure_status']=='INSUFFICIENT_CONTEXT'


def test_upstream_entity_attention_without_changing_source():
    from member2_intelligence.overlooked_conditions import attention
    clause={'text':'These amounts apply.','category':'NON_FINANCIAL','entities':[{'type':'PROCESSING_FEE','value':'INR 200'}]}
    result=attention(clause)
    assert result['attention_flag']
    assert result['relevant_financial_amounts']==['INR 200']
    assert clause['text']=='These amounts apply.'


class FakeEncoder:
    def encode(self,texts):return np.array([[1.,0.] if x.startswith('fee') else [0.,1.] for x in texts],dtype='float32')


@pytest.mark.parametrize('backend',['numpy','faiss'])
def test_retrieval_scope_self_dedup(backend):
    c=[{'document_id':'D','clause_id':'A','text':'fee one'},
       {'document_id':'D','clause_id':'B','text':'fee two'},
       {'document_id':'UNRELATED','clause_id':'C','text':'fee three'}]
    r=SemanticRetriever(FakeEncoder(),backend,5,.5)
    pairs=r.pairs(c)
    assert len(pairs)==1
    assert pairs[0][2]==pytest.approx(1.)


def test_retrieval_metric_denominator():
    scores=retrieval_metrics({'Q':['A']},{'Q':['A','B']},3)
    assert scores=={'precision_at_k':1/3,'recall_at_k':.5,'mrr_at_k':1.}


def test_unlabelled_rows_rejected():
    rows=load_dataset(ROOT/'data/samples/synthetic_classification.csv',True,True)
    rows[0]['annotation_status']='unannotated'
    with pytest.raises(ValueError,match='verified labels'):validate_rows(rows,True,True)


def test_duplicate_document_and_text_leakage():
    rows=load_dataset(ROOT/'data/samples/synthetic_classification.csv',True,True)
    row=copy.deepcopy(rows[0]);row['document_id']='OTHER';row['split']='test';rows.append(row)
    with pytest.raises(ValueError,match='Near-duplicate'):validate_rows(rows)


def test_grouped_calibrated_training_roundtrip(tmp_path):
    rows=load_dataset(ROOT/'data/samples/synthetic_classification.csv',True,True)
    train=[r for r in rows if r['split']=='train']
    model=SVMClassifier().fit([r['clause_text'] for r in train],[r['primary_label'] for r in train],[r['document_id'] for r in train])
    path=tmp_path/'model.joblib';model.save(path)
    analyzer=model.model.calibrated_classifiers_[0].estimator.named_steps['tfidf'].build_analyzer()
    tokens=analyzer('Not 2% but 12.5% or ₹ 5.')
    assert {'not','2%','12.5%','₹','5'}<=set(tokens)
    pred=SVMClassifier.load(path).predict_one('A processing fee applies.')
    assert 0 <= pred['classification_confidence'] <= 1
    assert pred==model.predict_one('A processing fee applies.')
    from member2_intelligence.tfidf_classifier import TfidfClassifier
    assert TfidfClassifier.load(path).predict_one('A processing fee applies.')==pred
    with pytest.raises(ValueError,match='document was used'):
        model.assert_evaluation_independent([train[0]])
    clone={**train[0],'document_id':'UNSEEN'}
    with pytest.raises(ValueError,match='duplicates'):
        model.assert_evaluation_independent([clone])
    model.assert_evaluation_independent([r for r in rows if r['split']=='test'])


def test_pair_validator_rejects_self_pair():
    import csv
    from scripts.validate_dataset import validate_pairs
    with (ROOT/'data/samples/synthetic_pairs.csv').open(encoding='utf-8',newline='') as f:rows=list(csv.DictReader(f))
    validate_pairs(rows)
    rows[0]['clause_b_id']=rows[0]['clause_a_id']
    with pytest.raises(ValueError,match='self pair'):validate_pairs(rows)


def test_training_insufficient_groups():
    with pytest.raises(ValueError,match='three training'):SVMClassifier().fit(['one','two'],['A','B'],['D','D'])


def test_cv_duplicate_groups_merge():
    with pytest.raises(ValueError,match='three training'):
        SVMClassifier().fit(['same fee applies']*6,['A','B']*3,['D1','D1','D2','D2','D3','D3'])


def test_no_financial_clauses():
    result=FinancialIntelligenceEngine(mode='rules').analyze({'document_id':'D','clauses':[]})
    assert result['summary']['total_clauses']==0 and not result['possible_contradictions']


def test_different_products_and_dates():
    a={'text':'Personal loans carry no foreclosure fee.','category':'FORECLOSURE_PREPAYMENT_CHARGE'}
    b={'text':'Home loans carry a foreclosure charge of 4%.','category':a['category']}
    assert assess_pair(a,b)[0]=='CONSISTENT_DIFFERENT_SCOPE'
    b['text']='The foreclosure charge is 4% in 2025.'
    assert assess_pair(a,b)[0]=='REQUIRES_REVIEW'


def test_negated_waiver():
    from member2_intelligence.financial_rules import no_charge
    assert not no_charge('No fees are waived.')


def test_real_model_demo_artifact():
    import jsonschema
    path=ROOT/'evaluation/reports/demo_ml.json'
    if not path.exists():pytest.skip('Run the ML demonstration first')
    result=json.loads(path.read_text(encoding='utf-8'))
    jsonschema.validate(result,json.loads((ROOT/'schemas/output.schema.json').read_text()))
    assert result['provenance']['mode']=='ml'
    assert result['possible_contradictions'][0]['nli_forward'] is not None
    for pair in result['possible_contradictions']:
        assert sum(pair['nli_forward']['probabilities'].values())==pytest.approx(1.)


def test_nli_batch_keeps_abstention_positions_and_label_mapping():
    import torch
    from types import SimpleNamespace
    from member2_intelligence import EngineConfig
    from member2_intelligence.contradiction_detector import NLIPredictor
    class Tokenizer:
        def __call__(self,a,b,truncation=False):
            assert not truncation
            return {'input_ids':[1]*(513 if a=='long' else 3)}
        def pad(self,rows,padding=True,return_tensors='pt'):
            return {'input_ids':torch.tensor([x['input_ids'] for x in rows])}
    class Model:
        config=SimpleNamespace(max_position_embeddings=512)
        def __call__(self,input_ids):
            return SimpleNamespace(logits=torch.tensor([[1.,3.,2.]]*len(input_ids)))
    predictor=NLIPredictor.__new__(NLIPredictor)
    predictor.config=EngineConfig(batch_size=2);predictor.device='cpu'
    predictor.tokenizer=Tokenizer();predictor.model=Model()
    predictor.labels={0:'NEUTRAL',1:'ENTAILMENT',2:'CONTRADICTION'}
    output=predictor.predict_pairs([('short','b'),('long','b'),('short','b')])
    assert output[1] is None
    assert output[0]['label']==output[2]['label']=='ENTAILMENT'
    assert predictor.predict_pairs([])==[]


def test_engine_batches_all_nli_candidates_without_dropping_pairs():
    from member2_intelligence import EngineConfig
    class MockNLI:
        def __init__(self): self.batch_sizes=[]
        def predict_pairs(self,pairs):
            self.batch_sizes.append(len(pairs))
            return [{'label':'NEUTRAL','probabilities':{'ENTAILMENT':0.1,'NEUTRAL':0.8,'CONTRADICTION':0.1}} for _ in pairs]
    engine=FinancialIntelligenceEngine(config=EngineConfig(batch_size=2),mode='rules')
    nli=MockNLI();engine.nli=nli
    payload={'document_id':'D','clauses':[{'clause_id':f'C{i}','page_number':i,'text':f'A processing fee of {i}% applies.'} for i in (1,2,3)]}
    progress=[]
    engine.analyze(payload,progress_callback=lambda stage,pct: progress.append((stage,pct)))
    assert nli.batch_sizes==[4,2]
    assert sum(nli.batch_sizes)==2*3  # all three unordered candidate pairs, both directions
    assert engine.last_timings['candidate_pair_count']==3
    assert engine.last_timings['nli_input_count']==6
    assert engine.last_timings['unique_nli_input_count']==6
    assert [pct for _,pct in progress]==sorted(pct for _,pct in progress)
    assert progress[-1][0]=='Potential contradiction checks complete'


def test_engine_reuses_exact_duplicate_nli_inputs_without_dropping_pairs():
    from member2_intelligence import EngineConfig
    class MockNLI:
        def __init__(self): self.inputs=[]
        def predict_pairs(self,pairs):
            self.inputs.extend(pairs)
            return [{'label':'NEUTRAL','probabilities':{'ENTAILMENT':0.1,'NEUTRAL':0.8,'CONTRADICTION':0.1}} for _ in pairs]
    engine=FinancialIntelligenceEngine(config=EngineConfig(batch_size=2),mode='rules')
    nli=MockNLI();engine.nli=nli
    text='A processing fee applies under this agreement.'
    payload={'document_id':'D','clauses':[{'clause_id':f'C{i}','page_number':i,'text':text} for i in (1,2,3)]}
    result=engine.analyze(payload)
    assert engine.last_timings['candidate_pair_count']==3
    assert engine.last_timings['nli_input_count']==6
    assert engine.last_timings['unique_nli_input_count']==1
    assert len(nli.inputs)==1
    assert len(result['related_clauses'])==3
