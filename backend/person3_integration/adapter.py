"""Adapter converting Member 1 ExtractionResult into Member 2 DocumentInput payloads."""

from __future__ import annotations

from typing import Any, Optional

from finclause_extraction.schemas import Clause, ClauseType, Entity, ExtractionResult
from member2_intelligence.schemas import Category, DocumentInput

#: Map Member 1 EntityLabel -> Member 2 attention-compatible entity type.
M1_TO_M2_ENTITY_TYPE: dict[str, str] = {
    "INTEREST_RATE": "INTEREST_RATE",
    "PROCESSING_FEE": "PROCESSING_FEE",
    "PENALTY": "LATE_PAYMENT_PENALTY",
    "FORECLOSURE_CHARGE": "FORECLOSURE_CHARGE",
    "PREPAYMENT_CHARGE": "PREPAYMENT_CHARGE",
    "LOAN_AMOUNT": "LOAN_AMOUNT",
    "EMI": "EMI",
    "TENURE": "TENURE",
    "DATE": "DATE",
    "TAX": "ADDITIONAL_FEE",
    "OTHER_FINANCIAL_AMOUNT": "MONETARY_AMOUNT",
    "OTHER_PERCENTAGE": "OTHER_PERCENTAGE",
    "REPAYMENT_CONDITION": "REPAYMENT_CONDITION",
    "VARIABLE_INTEREST_CONDITION": "VARIABLE_INTEREST_CONDITION",
    "DEFAULT_CONDITION": "FINANCIAL_OBLIGATION",
    "DISCRETIONARY_CHANGE_CONDITION": "FINANCIAL_OBLIGATION",
    "SECURITY_CONDITION": "FINANCIAL_OBLIGATION",
    "CANCELLATION_CONDITION": "FINANCIAL_OBLIGATION",
    "EXCLUSION": "FINANCIAL_OBLIGATION",
}

#: User-friendly category labels for non-technical users.
CATEGORY_LABELS: dict[str, str] = {
    Category.INTEREST_RATE.value: "Interest Rate",
    Category.PROCESSING_FEE.value: "Processing Fee",
    Category.LATE_PAYMENT_PENALTY.value: "Late Payment Charges",
    Category.FORECLOSURE_PREPAYMENT_CHARGE.value: "Foreclosure & Prepayment Charges",
    Category.ADDITIONAL_FEE.value: "Additional Fees",
    Category.REPAYMENT_CONDITION.value: "Repayment Conditions",
    Category.VARIABLE_INTEREST_RATE.value: "Variable Interest Conditions",
    Category.OTHER_FINANCIAL_OBLIGATION.value: "Other Financial Obligations",
    Category.NON_FINANCIAL.value: "General / Non-Financial",
}

ENTITY_LABEL_FRIENDLY: dict[str, str] = {
    "INTEREST_RATE": "Interest Rate",
    "PROCESSING_FEE": "Processing Fee",
    "PENALTY": "Late Payment / Penalty",
    "FORECLOSURE_CHARGE": "Foreclosure Charge",
    "PREPAYMENT_CHARGE": "Prepayment Charge",
    "LOAN_AMOUNT": "Loan Amount",
    "EMI": "Monthly Instalment (EMI)",
    "TENURE": "Loan Tenure",
    "DATE": "Date",
    "TAX": "Tax / GST",
    "OTHER_FINANCIAL_AMOUNT": "Monetary Charge / Amount",
    "OTHER_PERCENTAGE": "Percentage Rate",
    "DURATION": "Duration",
    "GRACE_PERIOD": "Grace Period",
    "REPAYMENT_CONDITION": "Repayment Condition",
    "VARIABLE_INTEREST_CONDITION": "Variable Interest Condition",
    "DEFAULT_CONDITION": "Default Condition",
    "EXCLUSION": "Exclusion",
    "CANCELLATION_CONDITION": "Cancellation / Cooling-off",
    "DISCRETIONARY_CHANGE_CONDITION": "Discretionary Change Term",
    "SECURITY_CONDITION": "Security / Guarantee",
    "PREMIUM": "Insurance Premium",
    "SUM_INSURED": "Sum Insured",
    "CO_PAYMENT": "Co-Payment",
    "WAITING_PERIOD": "Waiting Period",
    "COVERAGE_LIMIT": "Coverage Limit",
}


def friendly_category(category: str) -> str:
    """Return a plain-English category label suitable for end users."""
    return CATEGORY_LABELS.get(category, category.replace("_", " ").title())


def _serialize_entity(entity: Entity) -> dict[str, Any]:
    """Convert a Member 1 Entity into Member 2's expected {type, value, ...} dict."""
    val: Any = entity.normalized_value
    if val is None:
        val = entity.cleaned_surface_text or entity.surface_text or entity.label
    return {
        "entity_id": entity.entity_id,
        "type": M1_TO_M2_ENTITY_TYPE.get(str(entity.label), str(entity.label)),
        "original_label": str(entity.label),
        "value": str(val),
        "surface_text": entity.surface_text,
        "cleaned_surface_text": entity.cleaned_surface_text,
        "normalized_value": entity.normalized_value,
        "numeric_value": entity.numeric_value,
        "unit": entity.unit,
        "currency": entity.currency,
        "page_number": entity.page_number,
        "bboxes": [b.model_dump(mode="json") for b in entity.bboxes],
        "attributes": dict(entity.attributes),
    }


def _should_skip_heading_only(clause: Clause, text: str) -> bool:
    """Skip standalone short headings with no entities so they don't pollute analysis."""
    ctype = str(clause.clause_type)
    if ctype in (ClauseType.HEADING.value, ClauseType.SECTION.value):
        if not clause.entity_ids and len(text.split()) <= 6:
            return True
    return False


def _convert_single_document(
    result: ExtractionResult,
    document_id_override: Optional[str] = None,
) -> dict[str, Any]:
    """Convert one ExtractionResult into a Member 2 document mapping."""
    doc_id = document_id_override or result.document_id or "doc_unknown"
    clauses_out: list[dict[str, Any]] = []

    for clause in result.clauses:
        text = (clause.cleaned_text or clause.original_text or "").strip()
        if not text:
            continue
        if _should_skip_heading_only(clause, text):
            continue

        page_number = clause.page_numbers[0] if clause.page_numbers else 1
        if page_number < 1:
            page_number = 1

        clause_entities = result.entities_for_clause(clause.clause_id)
        serialized_entities = [_serialize_entity(e) for e in clause_entities]

        source_loc = {
            "page_numbers": list(clause.page_numbers) or [page_number],
            "source_locations": [loc.model_dump(mode="json") for loc in clause.source_locations],
            "clause_type": str(clause.clause_type),
            "clause_number": clause.clause_number,
            "numbering_path": clause.numbering_path,
            "m1_simplified_text": clause.simplified_text,
            "original_text": clause.original_text,
            "entity_bboxes": [
                {
                    "entity_id": e.entity_id,
                    "label": str(e.label),
                    "page_number": e.page_number,
                    "bboxes": [b.model_dump(mode="json") for b in e.bboxes],
                }
                for e in clause_entities
                if e.bboxes
            ],
        }

        clauses_out.append(
            {
                "clause_id": clause.clause_id,
                "text": text,
                "page_number": int(page_number),
                "section_heading": clause.heading,
                "entities": serialized_entities,
                "source_location": source_loc,
            }
        )

    return {
        "document_id": doc_id,
        "document_name": result.filename or "loan_agreement.pdf",
        "clauses": clauses_out,
    }


def extraction_to_m2_payload(
    main_result: ExtractionResult,
    kfs_result: Optional[ExtractionResult] = None,
) -> dict[str, Any]:
    """Build and validate a Member 2 DocumentInput payload from Member 1 outputs.

    Args:
        main_result: ExtractionResult from the primary loan agreement PDF.
        kfs_result: Optional ExtractionResult from an accompanying Key Fact Statement PDF.

    Returns:
        Validated JSON-safe dictionary ready for ``FinancialIntelligenceEngine.analyze``.
    """
    payload = _convert_single_document(main_result)
    if kfs_result is not None:
        kfs_id = kfs_result.document_id or "kfs_doc"
        if kfs_id == payload["document_id"]:
            kfs_id = f"{kfs_id}_kfs"
        kfs_doc = _convert_single_document(kfs_result, document_id_override=kfs_id)
        kfs_doc["associated_document_id"] = payload["document_id"]
        payload["kfs"] = kfs_doc

    # Validate immediately against Member 2's strict contract.
    return DocumentInput.from_dict(payload).to_dict()
