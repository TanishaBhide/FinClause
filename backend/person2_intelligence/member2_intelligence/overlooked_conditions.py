"""Financial attention and evidence-linked, tentative KFS comparison."""
from .financial_rules import context, no_charge, rate_scope
from .quantities import quantity_signature, borrower_scope, quantities

ATTENTION = {'PROCESSING_FEE', 'LATE_PAYMENT_PENALTY', 'FORECLOSURE_PREPAYMENT_CHARGE',
             'ADDITIONAL_FEE', 'VARIABLE_INTEREST_RATE', 'OTHER_FINANCIAL_OBLIGATION', 'REPAYMENT_CONDITION'}


def attention(clause: dict) -> dict:
    ctx = context(clause['text'])
    entity_types={'PROCESSING_FEE','FORECLOSURE_CHARGE','PREPAYMENT_CHARGE','LATE_PAYMENT_PENALTY',
                  'ADDITIONAL_FEE','MONETARY_AMOUNT','MONEY','FINANCIAL_OBLIGATION'}
    financial_entities=[e for e in clause.get('entities',[]) if e.get('type','').upper() in entity_types]
    flag = clause['category'] in ATTENTION or bool(financial_entities)
    reason = 'Financial obligation or applicability condition deserves review.' if flag else None
    if financial_entities and clause['category']=='NON_FINANCIAL':
        reason='Upstream financial entities conflict with the non-financial classification; review the source context.'
    if flag and no_charge(clause['text']):
        reason = 'Charge waiver or no-charge condition deserves review alongside other repayment terms.'
    amounts=list(dict.fromkeys(ctx['amounts']+[str(e['value']) for e in financial_entities if e.get('value') is not None]))
    return {'attention_flag': flag, 'flag_reason': reason,
            'relevant_financial_amounts': amounts, 'applicability_conditions': ctx['conditions'],
            'exceptions': ctx['exceptions'], 'normalized_quantities': ctx['normalized_quantities'],
            'attention_kind': ('conditional_obligation' if ctx['conditions'] or ctx['exceptions'] else 'financial_obligation') if flag else None}


def compare_kfs(clause: dict, kfs_clauses: list[dict], retriever=None, available: bool=False) -> dict:
    base = {'kfs_available': available, 'disclosure_status': 'NOT_ASSESSED', 'kfs_matches': []}
    if not available or clause['category'] == 'NON_FINANCIAL':
        return base
    base['disclosure_status'] = 'INSUFFICIENT_CONTEXT'
    if not kfs_clauses:
        return base
    # Category agreement is required in addition to similarity to avoid conflating unrelated fees.
    candidates = [k for k in kfs_clauses if k['category'] == clause['category']]
    if retriever and candidates:
        matches = retriever.search([clause], candidates, cross_document=True)[0]['matches']
    else:
        matches = [{'clause_id': k['clause_id'], 'document_id': k['document_id'], 'similarity': None} for k in candidates]
    base['kfs_matches'] = matches
    for match in matches:
        evidence=next(k for k in candidates if k['clause_id']==match['clause_id'] and k['document_id']==match['document_id'])
        match.update(original_text=evidence['text'],page_number=evidence.get('page_number'))
    if not matches:
        base.update(disclosure_status='POSSIBLE_MISMATCH', disclosure_reason='No matching disclosure found in the supplied summary; verify completeness and wording.')
        return base
    found = [k for k in candidates if any(m['clause_id'] == k['clause_id'] for m in matches)]
    # Similar wording and amounts cannot establish a match across incompatible rate
    # regimes or different exception/temporal conditions.
    source_context=context(clause['text'])
    source_scope=rate_scope(clause['text'])
    compatible_scope=[]
    for k in found:
        target_context=context(k['text']);target_scope=rate_scope(k['text'])
        bs,bt=borrower_scope(clause['text']),borrower_scope(k['text'])
        if bs and bt and bs!=bt:continue
        if source_scope and target_scope and source_scope.isdisjoint(target_scope):continue
        conditions=source_context['conditions']+source_context['exceptions']+target_context['conditions']+target_context['exceptions']
        if conditions and clause['text'].strip().casefold()!=k['text'].strip().casefold():continue
        compatible_scope.append(k)
    if not compatible_scope:
        base.update(disclosure_status='INSUFFICIENT_CONTEXT',disclosure_reason='Related disclosure has unresolved or incompatible applicability/exception conditions.')
        return base
    amounts = quantity_signature(clause['text'])
    compatible = any((not amounts or amounts <= quantity_signature(k['text'])) and
                     no_charge(clause['text']) == no_charge(k['text']) for k in compatible_scope)
    if compatible:
        base.update(disclosure_status='POSSIBLE_MATCH', disclosure_reason='Related summary evidence found; applicability and calculation bases remain unverified.')
    else:
        source_values=quantities(clause['text'])
        evidence_values=[q for k in compatible_scope for q in quantities(k['text'])]
        unresolved=bool(source_values and not evidence_values)
        for q in source_values:
            for other in evidence_values:
                same_value=q['unit']==other['unit'] and q['value']==other['value']
                qualifiers_differ=(q['period'],q['basis'])!=(other['period'],other['basis'])
                incompatible_basis=any(q[k] and other[k] and q[k]!=other[k] for k in ['period','basis'])
                unresolved |= (same_value and qualifiers_differ) or incompatible_basis or 'UNSPECIFIED_DOLLAR' in {q['unit'],other['unit']}
        if unresolved:
            base.update(disclosure_status='INSUFFICIENT_CONTEXT',disclosure_reason='Related amounts have missing or incompatible calculation bases, currencies or periods; no mismatch is established.')
        else:
            base.update(disclosure_status='POSSIBLE_MISMATCH', disclosure_reason='Related summary evidence differs in amount or charge polarity; verify context.')
    return base
