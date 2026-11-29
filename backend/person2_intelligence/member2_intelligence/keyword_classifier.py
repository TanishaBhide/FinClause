"""Transparent ordered keyword baseline; scores are deliberately not probabilities."""
import re

PATTERNS = {
    'VARIABLE_INTEREST_RATE': r'floating|variable.rate|benchmark|(?:revis|reset|chang)\w*.{0,35}(?:interest|rate)|(?:interest|rate).{0,35}(?:revis|reset|chang)',
    'FORECLOSURE_PREPAYMENT_CHARGE': r'foreclos|pre.?pay|early (?:repay|clos)|before maturity',
    'LATE_PAYMENT_PENALTY': r'late.payment|delay\w*.{0,25}(?:payment|instal)|overdue|penal|default interest|dishonou?r',
    'PROCESSING_FEE': r'processing.{0,20}(?:fee|charg)|origination fee',
    'ADDITIONAL_FEE': r'administrat\w*.{0,15}(?:fee|charg)|stamp duty|service (?:fee|charg)|documentation|cancellation.{0,20}(?:fee|charg)|tax|gst|insurance premium',
    'INTEREST_RATE': r'interest|\bapr\b|per annum|p\.a\.',
    'REPAYMENT_CONDITION': r'\bemi\b|instal+ment|repay|payment.{0,20}(?:due|schedule)|due date',
    'OTHER_FINANCIAL_OBLIGATION': r'indemnif|reimburse|payable|borrower.{0,30}(?:pay|bear)|(?:fee|charge|cost|expense)s?',
}


class KeywordClassifier:
    """Baseline useful before annotations exist. Negations are retained in the source."""
    method = 'keyword'

    def predict(self, texts: list[str]) -> list[dict]:
        results = []
        for text in texts:
            labels = [label for label, pattern in PATTERNS.items() if re.search(pattern, text, re.I)]
            results.append({'category': labels[0] if labels else 'NON_FINANCIAL',
                            'secondary_labels': labels[1:], 'classification_confidence': None,
                            'low_confidence': None, 'classification_method': self.method})
        return results

    def predict_one(self, text: str) -> dict:
        return self.predict([text])[0]
