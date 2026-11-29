"""Conservative contextual rules. Numerical disagreement alone is not a contradiction."""
import re
from .quantities import quantities, quantity_signature, borrower_scope, ambiguous_reference

AMOUNT = re.compile(r'(?:₹|INR\s*|Rs\.?\s*)\d[\d,]*(?:\.\d+)?|\d+(?:\.\d+)?\s*%', re.I)
CONDITION = re.compile(r'\b(if|unless|provided|subject to|after|before|within|during|except|waiv|fixed|floating|effective|from\s+\d|up to|upto)\b', re.I)


def context(text: str) -> dict:
    fragments = [x.strip() for x in re.split(r'(?<=[.;])\s+', text) if x.strip()]
    return {'amounts': [q['original'] for q in quantities(text)], 'normalized_quantities': quantities(text),
            'conditions': [x for x in fragments if CONDITION.search(x)],
            'exceptions': [x for x in fragments if re.search(r'\bexcept|\bunless|\bwaiv|\bexcluding', x, re.I)]}


def rate_scope(text: str) -> set[str]:
    return {x for x in ['fixed', 'floating'] if re.search(r'\b' + x + r'[- ]rate\b', text, re.I)}


def no_charge(text: str) -> bool:
    if re.search(r'\bno\b[^.;]{0,35}\bwaiv|\bnot\b[^.;]{0,20}\bwaiv', text, re.I):
        return False
    return bool(re.search(r'without (?:any |additional )?(?:fees?|charges?)|no (?:\w+\s+){0,3}(?:fees?|charges?)|(?:fee|charge)s?[^.;]{0,12}(?:nil|zero|0%)', text, re.I))


def positive_charge(text: str) -> bool:
    amounts = [float(q['value']) for q in quantities(text)]
    return any(x > 0 for x in amounts) and bool(re.search(r'charge|fee|penalt', text, re.I)) and not no_charge(text)


def assess_pair(a: dict, b: dict, forward: dict | None=None, reverse: dict | None=None,
                threshold: float=.8) -> tuple[str, str]:
    """Return an assessment independently of original NLI output."""
    ta, tb = a['text'], b['text']
    sa, sb = rate_scope(ta), rate_scope(tb)
    if sa and sb and sa.isdisjoint(sb):
        return 'CONSISTENT_DIFFERENT_SCOPE', 'Clauses expressly concern different fixed/floating rate regimes.'
    ca, cb = context(ta), context(tb)
    ba,bb=borrower_scope(ta),borrower_scope(tb)
    exclusive=[{'salaried','self_employed'},{'individual','corporate'}]
    if any(ba & group and bb & group and (ba & group).isdisjoint(bb & group) for group in exclusive):
        return 'CONSISTENT_DIFFERENT_SCOPE', 'Clauses expressly apply to different borrower categories.'
    products = lambda t: set(re.findall(r'\b(home|personal|business|auto|vehicle|education)\s+loans?\b', t.lower()))
    pa,pb=products(ta),products(tb)
    if pa and pb and pa.isdisjoint(pb):
        return 'CONSISTENT_DIFFERENT_SCOPE', 'Clauses expressly concern different loan products.'
    same_topic = bool(a.get('category')) and a.get('category') == b.get('category') and a.get('category') != 'NON_FINANCIAL'
    conflict = same_topic and ((no_charge(ta) and positive_charge(tb)) or (no_charge(tb) and positive_charge(ta)))
    numerical = same_topic and ca['amounts'] and cb['amounts'] and quantity_signature(ta) != quantity_signature(tb)
    nli_conflict = any(x and x['probabilities'].get('CONTRADICTION', 0) >= threshold for x in [forward, reverse])
    if conflict or numerical or nli_conflict:
        dated = re.search(r'\b(?:19|20)\d{2}\b|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', ta+' '+tb)
        periods = re.search(r'\b\d+\s*(?:days?|months?|years?|instalments?|installments?)\b',ta+' '+tb,re.I)
        if ca['conditions'] or cb['conditions'] or ca['exceptions'] or cb['exceptions'] or dated or periods or ambiguous_reference(ta) or ambiguous_reference(tb):
            return 'REQUIRES_REVIEW', 'Apparent difference has conditional, temporal or exception language; applicability needs verification.'
        if conflict:
            return 'POSSIBLE_CONTRADICTION', 'Same financial topic contains a no-charge statement and a positive charge; confirm scope and overrides.'
        if numerical:
            return 'REQUIRES_REVIEW', 'Amounts differ; calculation bases, currencies, periods and applicability must be checked.'
        return 'REQUIRES_REVIEW', 'NLI suggests contradiction, but financial context is insufficient for a stronger assessment.'
    return 'NO_CONFLICT_DETECTED', 'No supported inconsistency detected; this is not proof of consistency.'
