"""Create openly synthetic development fixtures; never human-labelled research data."""
import csv,json
from pathlib import Path
from member2_intelligence.dataset_validator import REQUIRED

EXAMPLES={
 'INTEREST_RATE':['The annual interest rate is 12%.','Interest accrues at 15 percent per annum.','The borrowing rate equals 11% annually.'],
 'PROCESSING_FEE':['A processing fee of 2% is payable.','Loan origination attracts a processing charge.','Processing the application costs INR 900.'],
 'LATE_PAYMENT_PENALTY':['A late payment penalty of Rs. 500 applies.','Overdue instalments attract penal charges.','Delayed payment incurs a fine of INR 400.'],
 'FORECLOSURE_PREPAYMENT_CHARGE':['A foreclosure charge of 4% applies.','Prepayment is subject to a fee.','Closing this loan early costs three percent.'],
 'ADDITIONAL_FEE':['An administrative fee of Rs. 100 applies.','Stamp duty must be paid by the borrower.','Documentation services cost INR 200.'],
 'REPAYMENT_CONDITION':['The EMI is due on the fifth of each month.','Repayment shall be made in monthly instalments.','Pay the outstanding principal in twelve equal payments.'],
 'VARIABLE_INTEREST_RATE':['The floating interest rate resets quarterly.','The lender may revise the interest rate periodically.','Interest changes when the benchmark rate moves.'],
 'OTHER_FINANCIAL_OBLIGATION':['The borrower shall reimburse all recovery expenses.','The customer must indemnify the lender against collection costs.','Borrowers bear the cost of enforcing the debt.'],
 'NON_FINANCIAL':['This agreement is governed by Indian law.','Notices must be sent to the registered address.','Each party shall retain a signed copy of this contract.']}

TRAIN_VARIANTS={
 'INTEREST_RATE':['Borrowing attracts interest at 10% each year.','The annual percentage rate is twelve percent.','Daily interest uses a yearly rate of 14%.','Interest on principal accrues at 9% per annum.','The contractual lending rate equals 13%.'],
 'PROCESSING_FEE':['Processing this loan costs 1% upfront.','An origination processing charge is payable at sanction.','The application processing fee is INR 700.','The bank deducts a processing expense of 3%.','Pay Rs. 600 as the loan processing charge.'],
 'LATE_PAYMENT_PENALTY':['Failure to pay on time attracts a penalty.','An overdue EMI carries a charge of INR 300.','Delayed instalments incur penal interest.','A default surcharge is imposed for late repayment.','Pay a fine when the monthly payment is overdue.'],
 'FORECLOSURE_PREPAYMENT_CHARGE':['Paying off the loan early attracts a fee.','Foreclosing the account costs 3% of principal.','A part-prepayment penalty of 2% applies.','Early settlement requires an extra charge.','Prepayment before maturity incurs Rs. 900.'],
 'ADDITIONAL_FEE':['Documentation attracts a service charge.','Insurance premiums are deducted at disbursement.','The borrower must pay stamp duty.','A cancellation fee of INR 800 is payable.','GST is added to administrative charges.'],
 'REPAYMENT_CONDITION':['Repay the principal over 24 equal instalments.','Your scheduled EMI must arrive by the tenth.','The monthly repayment is collected by direct debit.','Payments are due every thirty days.','The amortisation schedule lists each instalment date.'],
 'VARIABLE_INTEREST_RATE':['Borrowing costs change with the benchmark rate.','The interest rate may be revised every quarter.','Floating rates are reset when repo rates move.','The bank can adjust the variable borrowing rate.','Interest follows a changing external benchmark.'],
 'OTHER_FINANCIAL_OBLIGATION':['Reimburse the bank for recovery expenses.','The borrower bears enforcement costs.','Customers indemnify the lender against collection losses.','All legal recovery expenditure is payable by the debtor.','The bank may recover expenses incurred in enforcing its rights.'],
 'NON_FINANCIAL':['Disputes are subject to the courts of Delhi.','The parties sign this document in two counterparts.','Send correspondence to the address stated above.','Headings are included only for convenience.','Indian courts have exclusive jurisdiction.']}


def main():
    path=Path('data/samples');rows=[]
    for group in range(6):
        for i,(label,texts) in enumerate(EXAMPLES.items()):
            rows.append(dict(document_id=f'SYN_TRAIN_{group}',clause_id=f'C{i}',lender='SYNTHETIC',page_number=1,
                clause_text=([texts[0]]+TRAIN_VARIANTS[label])[group],primary_label=label,secondary_labels='[]',source_url='',
                annotation_status='synthetic_fixture',data_origin='synthetic',split='train'))
    for split,index in [('validation',1),('test',2)]:
        for i,(label,texts) in enumerate(EXAMPLES.items()):
            rows.append(dict(document_id=f'SYN_{split}',clause_id=f'C{i}',lender='SYNTHETIC',page_number=1,
                clause_text=texts[index],primary_label=label,secondary_labels='[]',source_url='',
                annotation_status='synthetic_fixture',data_origin='synthetic',split=split))
    with (path/'synthetic_classification.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=REQUIRED);w.writeheader();w.writerows(rows)
    specs=[
      ('The borrower may prepay the loan without additional charges.','A foreclosure charge of 4% shall apply to all early repayments.','CONTRADICTION','POSSIBLE_CONTRADICTION','unconditional'),
      ('No foreclosure charges shall apply to floating-rate loans.','A foreclosure charge of 4% shall apply to fixed-rate loans.','NEUTRAL','CONSISTENT_DIFFERENT_SCOPE','fixed versus floating'),
      ('A processing fee of 2% applies.','A processing fee of 3% applies.','CONTRADICTION','REQUIRES_REVIEW','unknown calculation base'),
      ('No prepayment fee applies after 12 months.','A prepayment fee of 4% applies before 12 months.','NEUTRAL','REQUIRES_REVIEW','different periods'),
      ('A processing fee of 2% is payable.','The borrower must pay a processing fee of 2%.','ENTAILMENT','NO_CONFLICT_DETECTED','same obligation'),
      ('Interest is payable at 12% annually.','Notices are delivered by post.','NEUTRAL','NO_CONFLICT_DETECTED','unrelated'),
      ('No foreclosure fees apply unless the loan is fixed-rate.','Fixed-rate loans attract a foreclosure charge of 3%.','NEUTRAL','REQUIRES_REVIEW','exception'),
      ('The processing fee is 1% of sanctioned principal.','The processing fee is 2% of disbursed principal.','NEUTRAL','REQUIRES_REVIEW','different calculation bases'),
    ]
    pairs=[];clauses=[]
    for i,(a,b,label,assessment,context) in enumerate(specs):
        pairs.append(dict(pair_id=f'SYN_PAIR_{i}',document_id=f'SYN_DOC_{i}',clause_a_id='A',clause_a_text=a,
            clause_b_id='B',clause_b_text=b,nli_label=label,financial_assessment=assessment,applicability_context=context,
            annotation_reason='Constructed development fixture; label requires human review before research use.',
            data_origin='synthetic',annotation_status='synthetic_fixture',split='test'))
    with (path/'synthetic_pairs.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(pairs[0]));w.writeheader();w.writerows(pairs)
    texts=['The loan may be prepaid before maturity.','Early closure attracts a foreclosure fee.',
           'A processing fee is due at origination.','The lender charges for processing the application.',
           'Notices must be in writing.','Written communications go to the registered address.']
    data={'data_origin':'synthetic','annotation_status':'synthetic_fixture',
          'clauses':[{'document_id':'SYN_RET','clause_id':str(i),'text':text} for i,text in enumerate(texts)],
          'relevant':{str(i):[str(i^1)] for i in range(6)}}
    (path/'synthetic_retrieval.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
    document=json.loads((path/'mock_with_kfs.json').read_text(encoding='utf-8'))
    attention={'data_origin':'synthetic','annotation_status':'synthetic_fixture','document':document,
        'labels':{'C001':{'attention_flag':True,'disclosure_status':'POSSIBLE_MATCH'},
                  'C002':{'attention_flag':True,'disclosure_status':'POSSIBLE_MISMATCH'},
                  'C003':{'attention_flag':True,'disclosure_status':'POSSIBLE_MISMATCH'},
                  'C004':{'attention_flag':False,'disclosure_status':'NOT_ASSESSED'}}}
    (path/'synthetic_attention.json').write_text(json.dumps(attention,indent=2),encoding='utf-8')


if __name__=='__main__':main()
