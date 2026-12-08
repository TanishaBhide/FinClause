"""End-to-end orchestration connecting Member 1, Member 2, and Member 3 modules."""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from finclause_extraction import ExtractionConfig, ExtractionResult, analyze_pdf_bytes, get_pipeline
from member2_intelligence import EngineConfig, FinancialIntelligenceEngine
from member2_intelligence.clause_classifier import SVMClassifier
from member2_intelligence.intelligence_engine import ModelUnavailableError
from member2_intelligence.schemas import Category

from .adapter import ENTITY_LABEL_FRIENDLY, extraction_to_m2_payload, friendly_category
from .explainer import ClauseExplainer, ExplanationResult
from .validator import ValidationResult, validate_explanation
from .visualizations import build_chart_data

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_M2_CACHE = REPO_ROOT / "backend" / "person2_intelligence" / ".cache" / "finclause"
DEFAULT_MINILM_SVM = REPO_ROOT / "backend" / "person2_intelligence" / "models" / "weak" / "minilm_svm.joblib"
DEFAULT_TFIDF_SVM = REPO_ROOT / "backend" / "person2_intelligence" / "models" / "weak" / "tfidf_svm.joblib"

_USER_FRIENDLY_ERRORS: dict[str, str] = {
    "FILE_NOT_FOUND": "The selected PDF file could not be found.",
    "INVALID_PDF": "The uploaded file is not a valid or readable PDF document. Please check the file and try again.",
    "UNSUPPORTED_FORMAT": "This file format is not supported. Please upload a standard PDF (.pdf) document.",
    "ENCRYPTED_PDF": "This PDF is password-protected. Please upload an unlocked copy of the agreement.",
    "EMPTY_DOCUMENT": "The uploaded PDF contains no pages.",
    "INTERNAL_ERROR": "An unexpected issue occurred while reading this PDF. Please try another document.",
}

_CATEGORY_WHY_MATTERS: dict[str, str] = {
    Category.INTEREST_RATE.value: "Determines the core borrowing cost charged on your loan.",
    Category.PROCESSING_FEE.value: "An upfront charge that reduces your net payout or increases total borrowing cost.",
    Category.LATE_PAYMENT_PENALTY.value: "Extra charges or penalty interest triggered if an EMI is delayed or an auto-debit fails.",
    Category.FORECLOSURE_PREPAYMENT_CHARGE.value: "Fees or lock-in rules that affect how much it costs to pay off or close your loan early.",
    Category.ADDITIONAL_FEE.value: "Ancillary fees, taxes, or service charges payable in addition to principal and interest.",
    Category.REPAYMENT_CONDITION.value: "Defines how, when, and by what payment method you must repay instalments.",
    Category.VARIABLE_INTEREST_RATE.value: "Allows your interest rate and EMI/tenure to change over time based on benchmark resets.",
    Category.OTHER_FINANCIAL_OBLIGATION.value: "Sets financial responsibilities, indemnities, security obligations, or default consequences.",
}


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def resolve_cache_dir(cache_dir: Optional[Path | str] = None) -> Path:
    raw = str(cache_dir) if cache_dir is not None else os.environ.get("FINCLAUSE_CACHE_DIR")
    if not raw:
        return DEFAULT_M2_CACHE.resolve()
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (REPO_ROOT / p).resolve()


def resolve_classifier_path() -> Optional[Path]:
    raw = os.environ.get("FINCLAUSE_CLASSIFIER_PATH")
    if not raw:
        return None
    p = Path(raw)
    return p.resolve() if p.is_absolute() else (REPO_ROOT / p).resolve()


class FinClauseSystemError(RuntimeError):
    """User-facing error with clear plain-language guidance (never a raw traceback)."""

    def __init__(self, message: str, detail: Optional[str] = None, code: str = "PROCESSING_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail
        self.code = code


@dataclass
class FinClauseAnalysisResult:
    """Complete integrated output consumed by the FastAPI backend and React frontend."""

    document_id: str
    filename: str
    total_pages: int
    pdf_bytes: bytes
    document_type: str
    analysis_mode: str  # "ml" | "rules"
    classifier_used: str
    nli_available: bool
    overview: dict[str, Any]
    conditions: list[dict[str, Any]]
    important_conditions: list[dict[str, Any]]
    inconsistencies: list[dict[str, Any]]
    entities: list[dict[str, Any]]
    pages: list[dict[str, Any]]
    charts: dict[str, Any]
    presentation: dict[str, Any] = field(default_factory=dict)
    extracted_clauses: list[dict[str, Any]] = field(default_factory=list)
    performance_timings: dict[str, float] = field(default_factory=dict)
    notices: list[str] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    m1_result: Optional[ExtractionResult] = None
    m2_result: Optional[dict[str, Any]] = None

    def to_api_dict(self) -> dict[str, Any]:
        """Serialize analysis into a JSON-ready payload for the React frontend."""
        return {
            "document_id": self.document_id,
            "filename": self.filename,
            "total_pages": self.total_pages,
            "document_type": self.document_type,
            "analysis_mode": self.analysis_mode,
            "classifier_used": self.classifier_used,
            "nli_available": self.nli_available,
            "overview": self.overview,
            "conditions": self.conditions,
            "important_conditions": self.important_conditions,
            "inconsistencies": self.inconsistencies,
            "entities": self.entities,
            "pages": self.pages,
            "charts": self.charts,
            "presentation": self.presentation,
            "extracted_clauses": self.extracted_clauses,
            "performance_timings": self.performance_timings,
            "notices": self.notices,
            "warnings": self.warnings,
            "disclaimer": (
                "FinClause extracts and organizes loan terms for human review. "
                "Automated classifications, explanations, and contradiction flags are not legal advice or legally conclusive."
            ),
        }


def create_engine(
    *,
    prefer_ml: Optional[bool] = None,
    use_weak_svm: bool = True,
    local_files_only: Optional[bool] = None,
    cache_dir: Optional[Path | str] = None,
    contradiction_threshold: Optional[float] = None,
) -> tuple[FinancialIntelligenceEngine, list[str]]:
    """Initialize Member 2's engine once, loading optional calibrated SVM and handling missing weights safely."""
    notices: list[str] = []
    use_ml = env_bool("FINCLAUSE_PREFER_ML", True) if prefer_ml is None else prefer_ml
    offline = env_bool("FINCLAUSE_LOCAL_FILES_ONLY", True) if local_files_only is None else local_files_only
    threshold = (
        float(os.environ.get("FINCLAUSE_CONTRADICTION_THRESHOLD", "0.80"))
        if contradiction_threshold is None
        else contradiction_threshold
    )
    resolved_cache = str(resolve_cache_dir(cache_dir))
    custom_classifier = resolve_classifier_path()

    config = EngineConfig(
        cache_dir=resolved_cache,
        local_files_only=offline,
        contradiction_threshold=threshold,
        # Scoring every candidate pair took ~15 min for a 23-page agreement on CPU; the most similar
        # pairs are scored first. 0 disables the cap.
        max_nli_pairs=int(os.environ.get("FINCLAUSE_MAX_NLI_PAIRS", "120")),
    )

    if use_ml:
        try:
            engine = FinancialIntelligenceEngine(config, mode="ml", backend="numpy")
            clf_path = custom_classifier or (DEFAULT_MINILM_SVM if use_weak_svm else None)
            if clf_path and clf_path.is_file():
                try:
                    engine.classifier = SVMClassifier.load(clf_path, engine.encoder)
                except Exception as exc:
                    log.warning("Could not load MiniLM SVM classifier, using default classifier: %s", exc)
                    notices.append(
                        "Using keyword-assisted clause categorization because the saved classifier artifact could not be loaded."
                    )
            return engine, notices
        except ModelUnavailableError as exc:
            log.info("ML weights unavailable, falling back to rules mode: %s", exc)
            notices.append(
                "Rule-based analysis mode is active because local AI language models are not cached on this machine. "
                "Semantic comparison and NLI contradiction scoring require cached MiniLM/DeBERTa weights."
            )
        except Exception as exc:
            log.warning("Unexpected ML initialization issue, falling back to rules mode: %s", exc)
            notices.append("AI model initialization failed; rule-based financial analysis mode was used instead.")

    engine = FinancialIntelligenceEngine(config, mode="rules", backend="numpy")
    clf_path = custom_classifier or (DEFAULT_TFIDF_SVM if use_weak_svm else None)
    if clf_path and clf_path.is_file():
        try:
            loaded = SVMClassifier.load(clf_path)
            if loaded.kind == "tfidf":
                engine.classifier = loaded
        except Exception as exc:
            log.warning("Could not load TF-IDF SVM classifier: %s", exc)
    return engine, notices


def _friendly_extraction_notices(m1_result: ExtractionResult) -> list[str]:
    notices: list[str] = []
    seen: set[str] = set()
    for w in m1_result.warnings:
        code = w.code
        if code in seen:
            continue
        seen.add(code)
        if code in ("OCR_DISABLED", "OCR_UNAVAILABLE", "PAGE_NOT_EXTRACTED"):
            notices.append(
                "Some scanned pages could not be read because Tesseract OCR is unavailable or disabled. "
                "Displayed results cover only the readable pages."
            )
        elif code == "LOW_OCR_CONFIDENCE":
            notices.append(
                "Some pages were read from scanned images with lower text clarity; please verify exact figures against the document."
            )
        elif code == "AMBIGUOUS_DATE":
            notices.append("Some numeric dates (such as DD/MM/YYYY) were interpreted using day-first (Indian) format.")
    return notices


def _extract_overview(m1_result: ExtractionResult, conditions: list[dict[str, Any]]) -> dict[str, Any]:
    """Build Loan Overview strictly from actually extracted entities (never fabricated)."""
    def first_val(label: str) -> Optional[str]:
        matches = m1_result.entities_by_label(label)
        if not matches:
            return None
        # Prefer entities with an explicit normalized/numeric value over value-less mentions
        with_value = [m for m in matches if m.normalized_value is not None]
        if not with_value:
            return None
        ent = with_value[0]
        val = ent.normalized_value or ent.cleaned_surface_text or ent.surface_text
        if label == "INTEREST_RATE" and ent.attributes.get("rate_type"):
            val = f"{val} ({ent.attributes['rate_type']})"
        return val

    return {
        "loan_amount": first_val("LOAN_AMOUNT"),
        "interest_rate": first_val("INTEREST_RATE"),
        "loan_tenure": first_val("TENURE"),
        "emi": first_val("EMI"),
        "processing_fee": first_val("PROCESSING_FEE"),
        "financial_conditions_count": len(conditions),
    }


def _presentation_layer(conditions: list[dict[str, Any]], contradictions: list[dict[str, Any]]) -> dict[str, Any]:
    """Conservative presentation aggregation; raw clause evidence remains untouched."""
    def canonical(text: str) -> str:
        return re.sub(r"[^a-z0-9%]+", " ", text.lower()).strip()

    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for clause in conditions:
        # Merge only identical cleaned clauses. Similar wording can encode different scope.
        key = (clause["category"], canonical(clause.get("cleaned_text") or clause["original_text"]))
        groups.setdefault(key, []).append(clause)

    unique_conditions = []
    category_groups: dict[str, dict[str, Any]] = {}
    for (category, _), members in groups.items():
        first = members[0]
        pages = sorted({p for c in members for p in (c.get("page_numbers") or [c["page_number"]])})
        entry = {**first, "clause_ids": [c["clause_id"] for c in members], "page_numbers": pages,
                 "mention_count": len(members)}
        unique_conditions.append(entry)
        group = category_groups.setdefault(category, {"category": category, "label": first["friendly_category"],
                                                      "unique_count": 0, "mention_count": 0, "clause_ids": []})
        group["unique_count"] += 1
        group["mention_count"] += len(members)
        group["clause_ids"].extend(c["clause_id"] for c in members)

    def priority(c: dict[str, Any]) -> int:
        text = (c.get("original_text") or "").lower()
        score = 0
        if c.get("attention_flag"): score += 3
        if c.get("disclosure_status") == "POSSIBLE_MISMATCH": score += 4
        if c["category"] in {Category.LATE_PAYMENT_PENALTY.value, Category.FORECLOSURE_PREPAYMENT_CHARGE.value,
                              Category.ADDITIONAL_FEE.value, Category.VARIABLE_INTEREST_RATE.value}: score += 2
        if c.get("extracted_values"): score += 1
        if c.get("exceptions") or c.get("applicability_conditions"): score += 1
        if re.search(r"\b(may|at its discretion|without notice|sole discretion|not refundable)\b", text): score += 1
        return score

    ranked = sorted(unique_conditions, key=lambda c: (priority(c), c.get("page_number", 999)), reverse=True)
    # Remove duplicated unordered clause pairs; retain all unique pairs for review.
    seen_pairs: set[tuple[str, str]] = set()
    unique_pairs = []
    for pair in contradictions:
        key = tuple(sorted((pair["clause_a_id"], pair["clause_b_id"])))
        if key not in seen_pairs:
            seen_pairs.add(key)
            unique_pairs.append(pair)
    return {"unique_conditions": unique_conditions, "categories": sorted(category_groups.values(), key=lambda x: x["label"]),
            "prioritized_findings": ranked[:8], "potential_contradictions": unique_pairs,
            "executive_summary": {"obligation_count": len(unique_conditions),
                                  "review_count": len(ranked[:8]), "contradiction_count": len(unique_pairs)}}


def _collect_extracted_values(clause_dict: dict[str, Any], m1_entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect structured amounts, percentages, and durations present in this clause."""
    values: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for ent in m1_entities:
        lbl = str(ent.get("original_label") or ent.get("label") or "")
        if lbl in ("DATE",) or lbl.endswith("_CONDITION") or lbl == "EXCLUSION":
            continue
        val = ent.get("normalized_value") or ent.get("cleaned_surface_text") or ent.get("surface_text")
        if not val:
            continue
        friendly_lbl = ENTITY_LABEL_FRIENDLY.get(lbl, lbl.replace("_", " ").title())
        key = (friendly_lbl, str(val))
        if key in seen:
            continue
        seen.add(key)
        values.append({
            "label": friendly_lbl,
            "raw_label": lbl,
            "value": str(val),
            "numeric_value": ent.get("numeric_value"),
            "unit": ent.get("unit"),
            "currency": ent.get("currency"),
        })

    for q in clause_dict.get("normalized_quantities") or []:
        orig = q.get("original")
        if not orig:
            continue
        unit = q.get("unit") or ""
        kind = "Percentage" if unit == "PERCENT" else "Amount"
        if not any(orig in v["value"] or v["value"] in orig for v in values):
            key = (kind, str(orig))
            if key not in seen:
                seen.add(key)
                values.append({
                    "label": kind,
                    "raw_label": kind.upper(),
                    "value": str(orig),
                    "numeric_value": float(q["value"]) if q.get("value") else None,
                    "unit": unit,
                    "currency": unit if unit in ("INR", "USD", "EUR") else None,
                })

    return values


def _summarize_amounts_for_clause(extracted_values: list[dict[str, Any]], clause_dict: dict[str, Any]) -> str:
    """Summarize extracted amounts, percentages, or durations into a compact display string."""
    parts: list[str] = []
    seen: set[str] = set()
    for item in extracted_values:
        v = item.get("value")
        if v and v not in seen:
            seen.add(v)
            parts.append(v)
    for amt in clause_dict.get("relevant_financial_amounts") or []:
        if amt and str(amt) not in seen:
            seen.add(str(amt))
            parts.append(str(amt))
    return ", ".join(parts[:4]) if parts else "Not specified"


def _build_why_it_matters(clause_dict: dict[str, Any]) -> str:
    """Provide a concise, grounded explanation of why a clause matters to the borrower."""
    cat = str(clause_dict.get("category", ""))
    parts: list[str] = []
    if clause_dict.get("flag_reason"):
        parts.append(str(clause_dict["flag_reason"]))
    elif cat in _CATEGORY_WHY_MATTERS:
        parts.append(_CATEGORY_WHY_MATTERS[cat])
    else:
        parts.append(f"Identified as a {friendly_category(cat).lower()} term affecting your loan obligations.")

    if clause_dict.get("exceptions"):
        parts.append("Includes an exception or waiver that changes when the term applies.")
    elif clause_dict.get("applicability_conditions"):
        parts.append("Applies only under specific conditions or timelines.")

    if clause_dict.get("disclosure_status") == "POSSIBLE_MISMATCH":
        parts.append("Differs from the accompanying Key Fact Statement; confirm which figure governs.")
    return " ".join(parts)


def analyze_loan_agreement(
    pdf_bytes: bytes,
    filename: str = "loan_agreement.pdf",
    *,
    use_ocr: bool = True,
    kfs_pdf_bytes: Optional[bytes] = None,
    kfs_filename: str = "key_fact_statement.pdf",
    engine: Optional[FinancialIntelligenceEngine] = None,
    explainer: Optional[ClauseExplainer] = None,
    extraction_config: Optional[ExtractionConfig] = None,
    progress_callback: Optional[Callable[[str, float], None]] = None,
    document_id: Optional[str] = None,
    partial_callback: Optional[Callable[[dict[str, Any]], None]] = None,
) -> FinClauseAnalysisResult:
    """Run the complete Member 1 -> Member 2 -> Member 3 pipeline on uploaded PDF bytes."""
    def notify(msg: str, pct: float) -> None:
        if progress_callback is not None:
            progress_callback(msg, pct)

    if not pdf_bytes:
        raise FinClauseSystemError("The uploaded file is empty. Please upload a valid loan agreement PDF.", code="EMPTY_UPLOAD")

    cfg = extraction_config or ExtractionConfig(use_ocr=use_ocr, include_words=False)
    get_pipeline(cfg)

    notify("Extracting PDF text, scanned pages, clauses and financial details", 0.0)
    extraction_started = time.perf_counter()
    m1_result = analyze_pdf_bytes(pdf_bytes, filename=filename, use_ocr=use_ocr, config=cfg, document_id=document_id)
    extraction_seconds = time.perf_counter() - extraction_started

    if m1_result.extraction_status == "failed":
        err = m1_result.errors[0] if m1_result.errors else None
        msg = _USER_FRIENDLY_ERRORS.get(err.code if err else "", err.message if err else "Unable to read the PDF.")
        raise FinClauseSystemError(msg, detail=err.message if err else None, code=err.code if err else "EXTRACTION_FAILED")

    notify("PDF and financial extraction complete", 0.35)

    if not m1_result.clauses:
        unextracted = m1_result.metadata.unextracted_pages
        if unextracted:
            raise FinClauseSystemError(
                "This PDF appears to consist of scanned images, and OCR could not read text from it. "
                "Please ensure Tesseract OCR is installed or upload a text-based PDF.",
                code="OCR_REQUIRED",
            )
        raise FinClauseSystemError(
            "No readable clauses were found in this document. Please check that the PDF contains text.",
            code="NO_CLAUSES_FOUND",
        )

    # Persist useful Member 1 evidence before invoking Member 2. This allows the
    # client to explore exactly what was read even if a later model stage fails.
    entities_out = [
        {
            "entity_id": e.entity_id,
            "label": str(e.label),
            "friendly_label": ENTITY_LABEL_FRIENDLY.get(str(e.label), str(e.label).replace("_", " ").title()),
            "surface_text": e.surface_text,
            "normalized_value": e.normalized_value,
            "numeric_value": e.numeric_value,
            "unit": e.unit,
            "currency": e.currency,
            "clause_id": e.clause_id,
            "page_number": e.page_number,
            "bboxes": [b.model_dump(mode="json") for b in e.bboxes],
            "attributes": dict(e.attributes),
        }
        for e in m1_result.entities
    ]
    extracted_clause_items = []
    for clause in m1_result.clauses:
        clause_entities = m1_result.entities_for_clause(clause.clause_id)
        extracted_clause_items.append({
            "clause_id": clause.clause_id,
            "original_text": clause.original_text,
            "cleaned_text": clause.cleaned_text,
            "simplified_text": clause.simplified_text,
            "page_number": clause.page_numbers[0] if clause.page_numbers else 1,
            "page_numbers": list(clause.page_numbers),
            "section_heading": clause.heading,
            "source_locations": [loc.model_dump(mode="json") for loc in clause.source_locations],
            "entity_bboxes": [
                {"entity_id": e.entity_id, "label": str(e.label), "page_number": e.page_number,
                 "bboxes": [b.model_dump(mode="json") for b in e.bboxes]}
                for e in clause_entities if e.bboxes
            ],
        })

    if partial_callback is not None:
        partial_callback({"extraction_complete": True, "extracted_clauses": len(m1_result.clauses),
                          "extracted_entities": len(m1_result.entities), "financial_conditions_processed": 0,
                          "checked_findings": [], "contradictions_complete": False,
                          "overview": _extract_overview(m1_result, []),
                          "extracted_clause_items": extracted_clause_items,
                          "extracted_entity_items": entities_out})

    kfs_result: Optional[ExtractionResult] = None
    if kfs_pdf_bytes:
        notify("Reading the optional Key Fact Statement", 0.38)
        kfs_result = analyze_pdf_bytes(kfs_pdf_bytes, filename=kfs_filename, use_ocr=use_ocr, config=cfg,
                                       document_id=(document_id + "_kfs") if document_id else None)
        if kfs_result.extraction_status == "failed" or not kfs_result.clauses:
            kfs_result = None

    notify("Preparing source-linked clauses for analysis", 0.42)
    payload = extraction_to_m2_payload(m1_result, kfs_result=kfs_result)
    if not payload["clauses"]:
        raise FinClauseSystemError("No readable clauses remained after preprocessing this document.", code="NO_CLAUSES_FOUND")

    notices: list[str] = _friendly_extraction_notices(m1_result)
    if kfs_pdf_bytes and kfs_result is None:
        notices.append("The optional Key Fact Statement PDF could not be read and was skipped.")

    if engine is None:
        notify("Loading financial intelligence models", 0.46)
        engine, engine_notices = create_engine()
        notices.extend(engine_notices)

    notify("Classifying financial clauses", 0.50)
    intelligence_started = time.perf_counter()
    m2_result = engine.analyze(payload, progress_callback=progress_callback)
    intelligence_seconds = time.perf_counter() - intelligence_started

    if explainer is None:
        explainer = ClauseExplainer(
            use_flan_t5=env_bool("FINCLAUSE_USE_FLAN_T5", False),
            local_files_only=env_bool("FINCLAUSE_LOCAL_FILES_ONLY", True),
            cache_dir=str(resolve_cache_dir()),
            nli_predictor=engine.nli,
        )

    notify("Generating and validating plain-English explanations", 0.72)
    explanations_started = time.perf_counter()
    explainer.last_timings = {"generation_seconds": 0.0, "validation_seconds": 0.0,
                              "validation_cache_hits": 0.0}
    explanation_validation_cache: dict[tuple[str, str], ValidationResult] = {}
    m1_clauses_by_id = {c.clause_id: c for c in m1_result.clauses}
    clause_lookup: dict[str, dict[str, Any]] = {}
    conditions: list[dict[str, Any]] = []
    important_conditions: list[dict[str, Any]] = []

    classified_clauses = m2_result.get("classified_clauses", [])
    for clause_index, c_dict in enumerate(classified_clauses, start=1):
        cid = c_dict["clause_id"]
        src_loc = c_dict.get("source_location") or {}
        m1_clause = m1_clauses_by_id.get(cid)
        m1_ents = c_dict.get("entities") or []

        is_financial = c_dict.get("category") != Category.NON_FINANCIAL.value or bool(c_dict.get("attention_flag"))
        if is_financial:
            exp_res: ExplanationResult = explainer.explain(
                c_dict["original_text"],
                m1_simplified_text=src_loc.get("m1_simplified_text") or (m1_clause.simplified_text if m1_clause else None),
                validate_with_nli=(engine.nli is not None),
                validation_cache=explanation_validation_cache,
            )
        else:
            val_res: ValidationResult = validate_explanation(
                c_dict["original_text"], c_dict["original_text"], nli_predictor=None
            )
            exp_res = ExplanationResult(
                explanation=c_dict["original_text"],
                method="original_fallback",
                validation=val_res,
                fallback_used=False,
            )

        extracted_values = _collect_extracted_values(c_dict, m1_ents)
        amounts_summary = _summarize_amounts_for_clause(extracted_values, c_dict)
        why_matters = _build_why_it_matters(c_dict)

        record = {
            "clause_id": cid,
            "category": c_dict["category"],
            "friendly_category": friendly_category(c_dict["category"]),
            "classification_confidence": c_dict.get("classification_confidence"),
            "classification_method": c_dict.get("classification_method"),
            "extracted_values": extracted_values,
            "amounts_summary": amounts_summary,
            "explanation": exp_res.explanation,
            "explanation_method": exp_res.method,
            "validation_status": exp_res.validation.status,
            "validation_checks": exp_res.validation.checks,
            "validation_issues": exp_res.validation.issues,
            "nli_validation_label": exp_res.validation.nli_label,
            "fallback_used": exp_res.fallback_used,
            "fallback_message": exp_res.fallback_message,
            "original_text": src_loc.get("original_text") or c_dict["original_text"],
            "cleaned_text": c_dict["original_text"],
            "page_number": c_dict["page_number"],
            "page_numbers": src_loc.get("page_numbers") or [c_dict["page_number"]],
            "section_heading": c_dict.get("section_heading"),
            "clause_number": src_loc.get("clause_number"),
            "source_locations": src_loc.get("source_locations") or [],
            "entity_bboxes": src_loc.get("entity_bboxes") or [],
            "attention_flag": bool(c_dict.get("attention_flag")),
            "attention_kind": c_dict.get("attention_kind"),
            "flag_reason": c_dict.get("flag_reason"),
            "why_it_matters": why_matters,
            "why_pay_attention": why_matters if c_dict.get("attention_flag") else None,
            "applicability_conditions": c_dict.get("applicability_conditions") or [],
            "exceptions": c_dict.get("exceptions") or [],
            "disclosure_status": c_dict.get("disclosure_status"),
            "disclosure_reason": c_dict.get("disclosure_reason"),
            "kfs_matches": c_dict.get("kfs_matches") or [],
        }
        clause_lookup[cid] = record
        if is_financial:
            conditions.append(record)
        if record["attention_flag"]:
            important_conditions.append(record)
        if partial_callback is not None and conditions and len(conditions) % 5 == 0:
            partial_callback({"extraction_complete": True, "extracted_clauses": len(m1_result.clauses),
                              "extracted_entities": len(m1_result.entities),
                              "financial_conditions_processed": len(conditions),
                              "checked_findings": important_conditions[:8], "contradictions_complete": False})
        if classified_clauses:
            notify("Generating and validating plain-English explanations",
                   0.72 + 0.23 * clause_index / len(classified_clauses))

    inconsistencies: list[dict[str, Any]] = []
    for item in m2_result.get("possible_contradictions", []):
        ca = clause_lookup.get(item["clause_a_id"], {})
        cb = clause_lookup.get(item["clause_b_id"], {})
        nli_fwd = item.get("nli_forward") or {}
        nli_rev = item.get("nli_reverse") or {}
        nli_label = nli_fwd.get("label") or nli_rev.get("label")
        if nli_fwd.get("label") == "CONTRADICTION" or nli_rev.get("label") == "CONTRADICTION":
            nli_label = "CONTRADICTION"
        inconsistencies.append(
            {
                **item,
                "nli_summary_label": nli_label or "Unavailable (rule-based mode)",
                "clause_a_source_locations": ca.get("source_locations") or [],
                "clause_b_source_locations": cb.get("source_locations") or [],
                "clause_a_entity_bboxes": ca.get("entity_bboxes") or [],
                "clause_b_entity_bboxes": cb.get("entity_bboxes") or [],
            }
        )
    if partial_callback is not None:
        partial_callback({"extraction_complete": True, "extracted_clauses": len(m1_result.clauses),
                          "extracted_entities": len(m1_result.entities),
                          "financial_conditions_processed": len(conditions),
                          "checked_findings": important_conditions[:8],
                          "possible_contradictions": inconsistencies,
                          "contradictions_complete": True})
    notify("Explanations validated and source references attached", 0.95)

    pages_out = [
        {
            "page_number": p.page_number,
            "width": p.width,
            "height": p.height,
            "extraction_method": str(p.extraction_method),
            "ocr_applied": p.ocr_applied,
            "ocr_mean_confidence": p.ocr_mean_confidence,
        }
        for p in m1_result.pages
    ]

    warnings_out = [
        {
            "code": w.code,
            "message": w.message,
            "severity": w.severity,
            "page_number": w.page_number,
            "clause_id": w.clause_id,
        }
        for w in m1_result.warnings
    ]

    overview = _extract_overview(m1_result, conditions)
    charts = build_chart_data(conditions, entities_out)
    presentation = _presentation_layer(conditions, inconsistencies)
    doc_type = (m1_result.metadata.document_type or "loan_agreement").replace("_", " ").title()
    classifier_used = str(getattr(engine.classifier, "method", "keyword"))
    performance_timings = {"pdf_extraction_total_seconds": round(extraction_seconds, 4),
        "pdf_text_extraction_seconds": round(m1_result.metadata.stage_timings_seconds.get("pdf_text_extraction_seconds", 0), 4),
        "ocr_seconds": round(m1_result.metadata.stage_timings_seconds.get("ocr_seconds", 0), 4),
        "entity_extraction_seconds": round(m1_result.metadata.stage_timings_seconds.get("entity_extraction_seconds", 0), 4),
        "entity_model_initialization_seconds": round(m1_result.metadata.stage_timings_seconds.get("entity_model_initialization_seconds", 0), 4),
        "clause_segmentation_seconds": round(m1_result.metadata.stage_timings_seconds.get("clause_segmentation_seconds", 0), 4),
        "classification_seconds": round(getattr(engine, "last_timings", {}).get("classification_seconds", 0), 4),
        "embedding_seconds": round(getattr(engine, "last_timings", {}).get("embedding_seconds", 0), 4),
        "semantic_retrieval_seconds": round(getattr(engine, "last_timings", {}).get("similarity_search_seconds", 0), 4),
        "candidate_retrieval_seconds": round(getattr(engine, "last_timings", {}).get("retrieval_seconds", 0), 4),
        "candidate_generation_seconds": round(getattr(engine, "last_timings", {}).get("candidate_generation_seconds", 0), 4),
        "nli_seconds": round(getattr(engine, "last_timings", {}).get("nli_seconds", 0), 4),
        "explanation_and_validation_seconds": round(time.perf_counter() - explanations_started, 4),
        "explanation_generation_seconds": round(explainer.last_timings.get("generation_seconds", 0), 4),
        "explanation_validation_seconds": round(explainer.last_timings.get("validation_seconds", 0), 4),
        "explanation_validation_cache_hits": int(explainer.last_timings.get("validation_cache_hits", 0)),
        "candidate_pair_count": float(getattr(engine, "last_timings", {}).get("candidate_pair_count", 0)),
        "nli_input_count": float(getattr(engine, "last_timings", {}).get("nli_input_count", 0)),
        "unique_nli_input_count": float(getattr(engine, "last_timings", {}).get("unique_nli_input_count", 0))}

    notify("Analysis complete.", 1.0)
    return FinClauseAnalysisResult(
        document_id=m1_result.document_id,
        filename=m1_result.filename,
        total_pages=m1_result.total_pages,
        pdf_bytes=pdf_bytes,
        document_type=doc_type,
        analysis_mode=engine.mode,
        classifier_used=classifier_used,
        nli_available=engine.nli is not None,
        overview=overview,
        conditions=conditions,
        important_conditions=important_conditions,
        inconsistencies=inconsistencies,
        entities=entities_out,
        pages=pages_out,
        charts=charts,
        presentation=presentation,
        extracted_clauses=extracted_clause_items,
        performance_timings=performance_timings,

        notices=notices,
        warnings=warnings_out,
        m1_result=m1_result,
        m2_result=m2_result,
    )
