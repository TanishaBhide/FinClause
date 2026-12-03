"""Structured chart datasets backed strictly by extracted loan agreement data (for Recharts)."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .adapter import ENTITY_LABEL_FRIENDLY, friendly_category

_CHARGE_LABELS = frozenset({
    "PROCESSING_FEE",
    "PENALTY",
    "FORECLOSURE_CHARGE",
    "PREPAYMENT_CHARGE",
    "OTHER_FINANCIAL_AMOUNT",
    "EMI",
    "TAX",
    "PREMIUM",
})

_PERCENT_UNITS = frozenset({
    "percent",
    "percent_per_annum",
    "percent_per_month",
    "percent_per_day",
    "basis_points",
})


def build_category_distribution(conditions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Count identified financial conditions by user-friendly category."""
    financial = [c for c in conditions if c.get("category") != "NON_FINANCIAL"]
    if not financial:
        return []
    counts = Counter(str(c["category"]) for c in financial)
    rows = [
        {"category": cat, "label": friendly_category(cat), "count": count}
        for cat, count in counts.items()
    ]
    rows.sort(key=lambda r: (-r["count"], r["label"]))
    return rows


def build_monetary_charges(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate extracted INR monetary charges/payments (never fabricates amounts)."""
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, float]] = set()
    for ent in entities:
        label = str(ent.get("label", ""))
        num = ent.get("numeric_value")
        unit = ent.get("unit")
        currency = ent.get("currency")
        if label not in _CHARGE_LABELS or num is None or float(num) <= 0:
            continue
        if unit in _PERCENT_UNITS:
            continue
        if currency not in (None, "INR"):
            continue
        val = float(num)
        key = (label, val)
        if key in seen:
            continue
        seen.add(key)
        friendly = ENTITY_LABEL_FRIENDLY.get(label, label.replace("_", " ").title())
        page_num = ent.get("page_number") or 1
        rows.append(
            {
                "label": f"{friendly} (p.{page_num})",
                "short_label": friendly,
                "entity_label": label,
                "amount": val,
                "formatted": ent.get("normalized_value") or f"{val:g}",
                "currency": currency or "INR (assumed)",
                "page_number": int(page_num),
                "clause_id": ent.get("clause_id") or "",
            }
        )
    rows.sort(key=lambda r: r["amount"], reverse=True)
    return rows


def build_percentage_rates(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate extracted percentage rates and percentage-based charges."""
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, float, str]] = set()
    for ent in entities:
        unit = str(ent.get("unit") or "")
        num = ent.get("numeric_value")
        if num is None or not unit.startswith("percent"):
            continue
        val = float(num)
        if val <= 0:
            continue
        label = str(ent.get("label", ""))
        key = (label, val, unit)
        if key in seen:
            continue
        seen.add(key)
        friendly = ENTITY_LABEL_FRIENDLY.get(label, label.replace("_", " ").title())
        period_tag = ""
        if unit == "percent_per_month":
            period_tag = " / mo"
        elif unit == "percent_per_annum":
            period_tag = " p.a."
        elif unit == "percent_per_day":
            period_tag = " / day"
        page_num = ent.get("page_number") or 1
        rows.append(
            {
                "label": f"{friendly} (p.{page_num}){period_tag}",
                "short_label": f"{friendly}{period_tag}",
                "entity_label": label,
                "rate": val,
                "formatted": ent.get("normalized_value") or f"{val:g}%",
                "period": period_tag.strip() or "one-time / unspecified",
                "page_number": int(page_num),
                "clause_id": ent.get("clause_id") or "",
            }
        )
    rows.sort(key=lambda r: r["rate"], reverse=True)
    return rows


def build_chart_data(conditions: list[dict[str, Any]], entities: list[dict[str, Any]]) -> dict[str, Any]:
    """Build all Recharts-ready datasets from actual extracted results."""
    return {
        "category_distribution": build_category_distribution(conditions),
        "monetary_charges": build_monetary_charges(entities),
        "percentage_rates": build_percentage_rates(entities),
    }
