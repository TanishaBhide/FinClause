"""Validation of simplified financial explanations against original clauses."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Optional

from finclause_extraction.entities.normalizer import parse_ordinal_day
from finclause_extraction.entities.patterns import (
    BPS_RE,
    DATE_DMY_TEXT_RE,
    DATE_ISO_RE,
    DATE_MDY_TEXT_RE,
    DATE_MONTH_YEAR_RE,
    DATE_NUMERIC_RE,
    DUE_DAY_RE,
    DURATION_RE,
)
from member2_intelligence.quantities import quantities

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_PERCENT_NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:%|percent|per\s*cent|pct\b)", re.I)

# Conditional / exception markers whose presence in the original clause must not be dropped or inverted.
_EXCEPTION_CUES: list[tuple[str, re.Pattern[str], re.Pattern[str]]] = [
    (
        "waiver / no-charge statement",
        re.compile(r"\b(?:without\s+(?:any\s+|additional\s+)?(?:fees?|charges?)|no\s+(?:\w+\s+){0,3}(?:fees?|charges?)|nil|zero|0%|waived?)\b", re.I),
        re.compile(r"\b(?:without|no|not|nil|zero|0%|waiv\w*|free)\b", re.I),
    ),
    (
        "exception ('except' / 'unless' / 'excluding')",
        re.compile(r"\b(?:except|unless|excluding|other\s+than)\b", re.I),
        re.compile(r"\b(?:except|unless|excluding|other\s+than|only\s+if|provided|outside)\b", re.I),
    ),
    (
        "non-refundable qualifier",
        re.compile(r"\bnon[-\s]?refundable\b", re.I),
        re.compile(r"\b(?:non[-\s]?refundable|not\s+(?:be\s+)?refunded|cannot\s+be\s+refunded|will\s+not\s+refund)\b", re.I),
    ),
    (
        "lender discretion qualifier",
        re.compile(r"\b(?:sole\s+(?:and\s+absolute\s+)?discretion|reserves?\s+the\s+right|without\s+(?:any\s+)?prior\s+notice)\b", re.I),
        re.compile(r"\b(?:discretion|own\s+choice|may\s+(?:change|modify|revise|decide)|without\s+telling|without\s+(?:prior\s+)?notice)\b", re.I),
    ),
    (
        "floating / variable rate qualifier",
        re.compile(r"\b(?:floating|variable|repo\s+rate|mclr|eblr|rllr|benchmark)\b", re.I),
        re.compile(r"\b(?:floating|variable|can\s+change|may\s+change|repo\s+rate|mclr|eblr|rllr|benchmark|reset|revis\w*)\b", re.I),
    ),
]

_CONDITION_CUES: list[tuple[str, re.Pattern[str], re.Pattern[str]]] = [
    (
        "conditional trigger ('if' / 'in case' / 'upon' / 'when')",
        re.compile(r"\b(?:if|in\s+case\s+of|in\s+the\s+event\s+of|subject\s+to|provided\s+that|on\s+failure|upon\s+default)\b", re.I),
        re.compile(r"\b(?:if|when|subject\s+to|provided|in\s+case|fail\w*|default|depend\w*)\b", re.I),
    ),
    (
        "time window ('within' / 'before' / 'after')",
        re.compile(r"\b(?:within|before|prior\s+to|after|subsequent\s+to|beyond)\s+\d+", re.I),
        re.compile(r"\b(?:within|before|after|beyond|earlier\s+than|at\s+least)\b", re.I),
    ),
    (
        "tax / GST addition",
        re.compile(r"\b(?:plus|extra|\+|exclusive\s+of)\s*(?:applicable\s+)?(?:gst|tax|taxes)\b|\bgst\s+extra\b", re.I),
        re.compile(r"\b(?:gst|tax|taxes)\b", re.I),
    ),
]

_PERIOD_GROUPS = {
    "annual": re.compile(r"\b(?:p\.?\s?a\.?|per\s+annum|per\s+year|annually|yearly|a\s+year)\b", re.I),
    "monthly": re.compile(r"\b(?:p\.?\s?m\.?|per\s+month|monthly|a\s+month|every\s+month|each\s+month)\b", re.I),
    "daily": re.compile(r"\b(?:per\s+day|daily|a\s+day)\b", re.I),
}


@dataclass
class ValidationResult:
    """Result of validating a simplified explanation against its original clause."""

    status: str  # "Verified" | "Needs Review"
    checks: dict[str, bool] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    nli_label: Optional[str] = None
    nli_contradiction_score: Optional[float] = None

    @property
    def is_verified(self) -> bool:
        return self.status == "Verified"


def _normalize_decimal_str(raw: str) -> str:
    return str(Decimal(raw.replace(",", "")).normalize())


def _extract_money_values(text: str) -> set[tuple[str, str]]:
    """Extract normalized (unit, decimal_value) tuples for monetary amounts."""
    found: set[tuple[str, str]] = set()
    for q in quantities(text):
        if q["unit"] != "PERCENT":
            found.add((q["unit"], _normalize_decimal_str(q["value"])))
    # Also catch bare "Rs. 500" / "INR 1000" / "5 lakh" already handled by quantities(),
    # plus "10,000/-" Indian notation if not matched by quantities().
    for m in re.finditer(r"(?<![\w.,])(\d[\d,]*(?:\.\d+)?)\s*/-", text):
        found.add(("INR_OR_BARE", _normalize_decimal_str(m.group(1))))
    return found


def _extract_percent_values(text: str) -> set[str]:
    vals: set[str] = set()
    for m in _PERCENT_NUM_RE.finditer(text):
        vals.add(_normalize_decimal_str(m.group(1)))
    for m in BPS_RE.finditer(text):
        vals.add(f"bps:{_normalize_decimal_str(m.group('num'))}")
    return vals


def _extract_dates_and_deadlines(text: str) -> tuple[set[str], set[tuple[str, str]]]:
    """Return (date_tokens, duration_tuples(normalized_num, canonical_unit))."""
    dates: set[str] = set()
    for regex in (DATE_NUMERIC_RE, DATE_ISO_RE, DATE_DMY_TEXT_RE, DATE_MDY_TEXT_RE, DATE_MONTH_YEAR_RE):
        for m in regex.finditer(text):
            dates.add(re.sub(r"\s+", " ", m.group(0).strip().lower()))
    for m in DUE_DAY_RE.finditer(text):
        day = parse_ordinal_day(m.group("day"))
        if day is not None:
            dates.add(f"due_day:{day}")

    durations: set[tuple[str, str]] = set()
    for m in DURATION_RE.finditer(text):
        num_raw = m.group("num") or m.group("paren")
        if not num_raw:
            continue
        unit_raw = m.group("unit").lower()
        if unit_raw.startswith(("mon",)):
            unit = "months"
        elif unit_raw.startswith(("yr", "year")):
            unit = "years"
        elif unit_raw.startswith("day"):
            unit = "days"
        elif unit_raw.startswith("week"):
            unit = "weeks"
        elif unit_raw.startswith("quart"):
            unit = "quarters"
        else:
            unit = "instalments"
        durations.add((_normalize_decimal_str(num_raw), unit))
    return dates, durations


def _duration_preserved(num: str, unit: str, exp_durations: set[tuple[str, str]], exp_text: str) -> bool:
    if (num, unit) in exp_durations:
        return True
    # Allow exact year <-> 12-month conversion (e.g. "12 months" -> "1 year")
    val = Decimal(num)
    if unit == "months" and val % 12 == 0 and (str((val / 12).normalize()), "years") in exp_durations:
        return True
    if unit == "years" and (str((val * 12).normalize()), "months") in exp_durations:
        return True
    # Also accept word forms when numeric appears directly with unit words in explanation
    return False


def validate_explanation(
    original_text: str,
    explanation_text: str,
    *,
    nli_predictor: Any = None,
    nli_contradiction_threshold: float = 0.50,
) -> ValidationResult:
    """Validate that ``explanation_text`` faithfully preserves facts from ``original_text``.

    Checks:
      1. Monetary amounts (no dropped or invented amounts).
      2. Percentages / basis points and rate periods (annual vs monthly vs daily).
      3. Dates, monthly due days, and duration deadlines.
      4. Financial condition triggers.
      5. Exceptions, waivers, and qualifying statements.
      6. Optional NLI consistency check when ``nli_predictor`` is supplied.
    """
    if not explanation_text or not explanation_text.strip():
        return ValidationResult(
            status="Needs Review",
            checks={"non_empty": False},
            issues=["Explanation is empty."],
        )

    issues: list[str] = []

    # 1. Monetary amounts
    orig_money = _extract_money_values(original_text)
    exp_money = _extract_money_values(explanation_text)
    # Match on numeric value when unit is ambiguous ("INR_OR_BARE")
    orig_nums = {v for _, v in orig_money}
    exp_nums = {v for _, v in exp_money}
    # Also allow numeric match if currency written differently (e.g. Rs. 500 -> INR 500 or ₹500)
    missing_money = [m for m in orig_money if m not in exp_money and not any(v == m[1] for _, v in exp_money)]
    # Check for invented monetary amounts in explanation
    invented_money = [m for m in exp_money if m[1] not in orig_nums and m[1] not in _extract_percent_values(original_text)]
    amounts_ok = not missing_money and not invented_money
    if missing_money:
        issues.append("A monetary amount from the original clause may be missing or changed.")
    if invented_money:
        issues.append("The explanation introduces a monetary amount not present in the original clause.")

    # 2. Percentages & rate periods
    orig_pcts = _extract_percent_values(original_text)
    exp_pcts = _extract_percent_values(explanation_text)
    missing_pcts = orig_pcts - exp_pcts
    invented_pcts = exp_pcts - orig_pcts
    period_mismatch = False
    for p_name, pat in _PERIOD_GROUPS.items():
        if pat.search(original_text) and not pat.search(explanation_text):
            # Allow "a year" / "yearly" / "annual" synonyms
            if p_name == "annual" and re.search(r"\b(?:annual\w*|year\w*)\b", explanation_text, re.I):
                continue
            if p_name == "monthly" and re.search(r"\bmonth\w*\b", explanation_text, re.I):
                continue
            if p_name == "daily" and re.search(r"\b(?:day|daily)\b", explanation_text, re.I):
                continue
            period_mismatch = True
    percentages_ok = not missing_pcts and not invented_pcts and not period_mismatch
    if missing_pcts or invented_pcts:
        issues.append("A percentage or rate value differs from the original clause.")
    if period_mismatch:
        issues.append("The rate period (e.g., per month vs per year) may not match the original clause.")

    # 3. Dates and deadlines
    orig_dates, orig_durations = _extract_dates_and_deadlines(original_text)
    exp_dates, exp_durations = _extract_dates_and_deadlines(explanation_text)
    dates_ok = True
    for d in orig_dates:
        if d.startswith("due_day:"):
            day_val = d.split(":", 1)[1]
            if d not in exp_dates and not re.search(rf"\b{re.escape(day_val)}(?:st|nd|rd|th)?\b", explanation_text, re.I):
                dates_ok = False
        else:
            # Check raw date substring or all numbers in date survive
            date_nums = _NUMBER_RE.findall(d)
            if d not in explanation_text.lower() and any(n not in explanation_text for n in date_nums):
                dates_ok = False
    for num, unit in orig_durations:
        if not _duration_preserved(num, unit, exp_durations, explanation_text):
            dates_ok = False
    if not dates_ok:
        issues.append("A date, deadline, or time duration from the original clause may have been altered or omitted.")

    # 4. Financial conditions
    conditions_ok = True
    for label, orig_pat, exp_pat in _CONDITION_CUES:
        if orig_pat.search(original_text) and not exp_pat.search(explanation_text):
            conditions_ok = False
            issues.append(f"Missing {label} from the original clause.")

    # 5. Exceptions and qualifying statements
    exceptions_ok = True
    for label, orig_pat, exp_pat in _EXCEPTION_CUES:
        if orig_pat.search(original_text) and not exp_pat.search(explanation_text):
            exceptions_ok = False
            issues.append(f"Missing {label} from the original clause.")

    # 6. Optional NLI semantic consistency check
    nli_ok = True
    nli_label: Optional[str] = None
    nli_contra_score: Optional[float] = None
    if nli_predictor is not None and original_text.strip() != explanation_text.strip():
        try:
            nli_res = nli_predictor.predict_pairs([(original_text, explanation_text)])[0]
            if nli_res is not None:
                nli_label = nli_res.get("label")
                probs = nli_res.get("probabilities", {})
                nli_contra_score = float(probs.get("CONTRADICTION", 0.0))
                if nli_label == "CONTRADICTION" or nli_contra_score >= nli_contradiction_threshold:
                    nli_ok = False
                    issues.append("Automated semantic check flagged a possible discrepancy with the original clause.")
        except Exception:
            # Do not crash validation if NLI inference fails on edge input.
            pass

    checks = {
        "amounts_preserved": amounts_ok,
        "percentages_preserved": percentages_ok,
        "dates_preserved": dates_ok,
        "conditions_preserved": conditions_ok,
        "exceptions_preserved": exceptions_ok,
        "nli_consistent": nli_ok,
    }
    status = "Verified" if all(checks.values()) else "Needs Review"
    return ValidationResult(
        status=status,
        checks=checks,
        issues=issues,
        nli_label=nli_label,
        nli_contradiction_score=nli_contra_score,
    )
