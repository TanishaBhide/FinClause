"""Comparable monetary/percentage values without guessing exchange rates or bases."""
import re
from decimal import Decimal

NUMBER=r'\d[\d,]*(?:\.\d+)?'
MONEY=re.compile(rf'(?P<currency>₹|INR|Rs\.?|rupees?|USD|US\$|\$|EUR|€)\s*(?P<value>{NUMBER})(?:\s*(?P<scale>lakhs?|lacs?|crores?|million|thousand))?',re.I)
TRAILING=re.compile(rf'(?P<value>{NUMBER})\s*(?P<scale>lakhs?|lacs?|crores?|million|thousand)?\s*(?P<currency>rupees?|INR|USD|EUR)\b',re.I)
PERCENT=re.compile(rf'(?P<value>{NUMBER})\s*(?:%|per\s*cent|percent)',re.I)


def quantities(text: str) -> list[dict]:
    values=[];occupied=[]
    for pattern,kind in [(MONEY,'money'),(TRAILING,'money'),(PERCENT,'percent')]:
        for m in pattern.finditer(text):
            if any(m.start()<b and m.end()>a for a,b in occupied):continue
            occupied.append(m.span());groups=m.groupdict()
            currency=groups.get('currency','').lower()
            unit=('INR' if currency in {'₹','inr','rs','rs.','rupee','rupees'} else
                  'USD' if currency in {'usd','us$'} else 'EUR' if currency in {'eur','€'} else
                  'UNSPECIFIED_DOLLAR' if currency=='$' else 'PERCENT')
            scale=(groups.get('scale') or '').lower()
            multiplier=100000 if scale.startswith(('lac','lakh')) else 10000000 if scale.startswith('crore') else 1000000 if scale=='million' else 1000 if scale=='thousand' else 1
            value=Decimal(groups['value'].replace(',',''))*multiplier
            vicinity=text[m.end():m.end()+90].lower()
            period=next((p for p,pat in [('year',r'^\s*(?:p\.?a\.?|per annum|per year|annually)'),
                ('month',r'^\s*(?:p\.?m\.?|per month|monthly)'),('day',r'^\s*(?:per day|daily)')] if re.search(pat,vicinity)),None)
            basis=next((b for b in ['overdue amount','outstanding principal','sanctioned amount','loan amount','unpaid instalment'] if b in vicinity),None)
            values.append({'original':m.group(),'value':str(value.normalize()),'unit':unit,
                'period':period,'basis':basis,'start':m.start(),'end':m.end()})
    return sorted(values,key=lambda q:q['start'])


def quantity_signature(text: str) -> set[tuple]:
    return {(q['unit'],q['value'],q['period'],q['basis']) for q in quantities(text)}


def borrower_scope(text: str) -> set[str]:
    low=text.lower()
    return {label for label,pat in [('salaried',r'\bsalaried\b'),('self_employed',r'\bself[- ]employed\b'),
        ('individual',r'(?<![\w-])individual borrowers?\b'),('corporate',r'\b(?:corporate|non-individual) borrowers?\b')]
        if re.search(pat,low)}


def ambiguous_reference(text: str) -> bool:
    return bool(re.search(r'\bas (?:set out|specified|provided|stated) (?:in|above|below)|\bsubject to\b|\b(?:schedule|annexure)\s*[A-Z0-9]*\b',text,re.I))
