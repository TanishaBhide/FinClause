"""Targeted regressions for annotation integrity, normalized quantities and API failures."""
import copy,json
from pathlib import Path
import pytest
from member2_intelligence.quantities import quantity_signature,borrower_scope
from member2_intelligence.financial_rules import assess_pair
from member2_intelligence.annotation_workflow import clean_candidates,verified_export
from member2_intelligence.evaluation import calibration_metrics,retrieval_metrics
from member2_intelligence.overlooked_conditions import compare_kfs
from member2_intelligence import FinancialIntelligenceEngine,EngineConfig
from member2_intelligence.intelligence_engine import ModelUnavailableError
from scripts.calibrate_nli_threshold import select_threshold


def candidate():
    return dict(document_id='D',clause_id='C',lender='Bank',page_number='1',
        clause_text='The borrower shall pay a processing fee of INR 1000 to the lender.',
        primary_label='',secondary_labels='[]',source_url='https://example.test/agreement.pdf',
        annotation_status='unannotated',data_origin='genuine',split='')


def test_lossless_cleaning_and_duplicate_quarantine():
    a=candidate();b={**a,'clause_id':'B'};c={**a,'clause_id':'X','clause_text':'Corrupt \ufffd fee'}
    clean,bad=clean_candidates([a,b,c]);assert len(clean)==1 and len(bad)==2
    assert clean[0]['clause_text']==a['clause_text'];assert 'exact_duplicate' in bad[0]['quality_issues']


def test_annotation_gate_and_source_identity():
    row=candidate();review={**row,'review_status':'unverified','suggested_label':'PROCESSING_FEE'}
    with pytest.raises(ValueError):verified_export([review],[row])
    review.update(review_status='human_verified',verified_label='PROCESSING_FEE',reviewer_id='reviewer-1')
    review['verified_secondary_labels']='["OTHER_FINANCIAL_OBLIGATION"]'
    assert verified_export([review],[row])[0]['annotation_status']=='human_annotated'
    assert verified_export([review],[row])[0]['secondary_labels']==review['verified_secondary_labels']
    review['clause_text']+=' Changed.'
    with pytest.raises(ValueError):verified_export([review],[row])


def test_pair_endpoint_leakage_across_documents():
    import csv
    from scripts.validate_dataset import validate_pairs
    with open('data/samples/synthetic_pairs.csv',encoding='utf-8',newline='') as f:row=next(csv.DictReader(f))
    first={**row,'split':'train'}
    second={**row,'pair_id':'other','document_id':'other','split':'test'}
    with pytest.raises(ValueError,match='near-duplicate'):validate_pairs([first,second])


@pytest.mark.parametrize('a,b',[
    ('Fee INR 1,000','Fee Rs. 1000.00'),('Fee 1 lakh rupees','Fee INR 100000'),
    ('Rate 2 percent per annum','Rate 2.0% per annum')])
def test_normalization_equivalence(a,b):
    assert quantity_signature(a)==quantity_signature(b)
    assert assess_pair({'text':a,'category':'PROCESSING_FEE'},{'text':b,'category':'PROCESSING_FEE'})[0]=='NO_CONFLICT_DETECTED'


@pytest.mark.parametrize('a,b',[
    ('Fee USD 100','Fee INR 100'),('Interest 2% per month','Interest 2% per annum'),
    ('Fee 2% of loan amount','Fee 2% of outstanding principal'),
    ('Repayment in 12 months; no fee.','Repayment in 24 months; fee INR 200.')])
def test_incomparable_numbers_do_not_confirm_conflict(a,b):
    assert assess_pair({'text':a,'category':'ADDITIONAL_FEE'},{'text':b,'category':'ADDITIONAL_FEE'})[0]!='POSSIBLE_CONTRADICTION'


def test_borrower_scope_and_missing_category():
    assert borrower_scope('non-individual borrowers')=={'corporate'}
    assert assess_pair({'text':'No prepayment fee for salaried borrowers.','category':'FORECLOSURE_PREPAYMENT_CHARGE'},
        {'text':'Prepayment fee 3% for self-employed borrowers.','category':'FORECLOSURE_PREPAYMENT_CHARGE'})[0]=='CONSISTENT_DIFFERENT_SCOPE'
    assert assess_pair({'text':'No fees.'},{'text':'Fee INR 400.'})[0]=='NO_CONFLICT_DETECTED'


def test_kfs_normalized_evidence_and_missing_input():
    a={'document_id':'D','clause_id':'A','page_number':1,'text':'Processing fee INR 1,000.','category':'PROCESSING_FEE'}
    b={'document_id':'K','clause_id':'B','page_number':3,'text':'Processing fee Rs. 1000.00.','category':'PROCESSING_FEE'}
    out=compare_kfs(a,[b],available=True)
    assert out['disclosure_status']=='POSSIBLE_MATCH'
    assert out['kfs_matches'][0]['original_text']==b['text'] and out['kfs_matches'][0]['page_number']==3
    assert compare_kfs(a,[],available=False)['disclosure_status']=='NOT_ASSESSED'
    a['text']='Processing fee 2%.';b['text']='Processing fee 2% of loan amount.'
    assert compare_kfs(a,[b],available=True)['disclosure_status']=='INSUFFICIENT_CONTEXT'


def test_calibration_metrics_known_values_and_hit_rate():
    m=calibration_metrics(['A','B'],[[.8,.2],[.3,.7]],['A','B'])
    assert m['multiclass_brier_sum']==pytest.approx(.13)
    assert m['top_label_ece']==pytest.approx(.25)
    assert retrieval_metrics({'Q':['A']},{'Q':['A']},3,True)['hit_rate_at_k']==1
    with pytest.raises(ValueError):calibration_metrics(['A'],[[.8,.8]],['A','B'])


def test_threshold_selection_cannot_use_test_or_weak_labels():
    rows=[dict(split='validation',data_origin='genuine',annotation_status='human_annotated',
        nli_label=label,contradiction_score=score) for label,score in [('CONTRADICTION',.9),('NEUTRAL',.1)]]
    assert select_threshold(rows)['selected']['f1']==1
    for field,value in [('split','test'),('annotation_status','machine_weak')]:
        changed=copy.deepcopy(rows);changed[0][field]=value
        with pytest.raises(ValueError):select_threshold(changed)


def test_missing_model_explicit_error(monkeypatch):
    from member2_intelligence import embeddings
    def unavailable(*args,**kwargs):raise OSError('missing local checkpoint')
    monkeypatch.setattr(embeddings,'MiniLMEncoder',unavailable)
    with pytest.raises(ModelUnavailableError,match='explicitly select'):FinancialIntelligenceEngine()


def test_context_schema_and_uncertainty():
    data={'document_id':'D','clauses':[{'clause_id':'A','page_number':1,'text':'No prepayment fee applies.','context_after':'Except for business purposes.'},
        {'clause_id':'B','page_number':2,'text':'Prepayment fee is 3%.'}]}
    result=FinancialIntelligenceEngine(mode='rules').analyze(data)
    assert result['possible_contradictions'][0]['financial_assessment']=='REQUIRES_REVIEW'
    assert result['possible_contradictions'][0]['contradiction_confidence'] is None
    import jsonschema
    jsonschema.validate(result,json.loads(Path('schemas/output.schema.json').read_text()))
    data['clauses'][0]['context_after']=42
    with pytest.raises(ValueError,match='context_after'):FinancialIntelligenceEngine(mode='rules').analyze(data)
