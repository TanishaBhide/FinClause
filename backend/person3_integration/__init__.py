"""FinClause Person 3 integration, explanation, validation, highlighting, and FastAPI package."""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_repo_paths() -> Path:
    """Ensure Member 1 and Member 2 packages are importable without modifying their source trees."""
    repo_root = Path(__file__).resolve().parents[2]
    p1_src = str(repo_root / "backend" / "person1_extraction" / "src")
    p2_root = str(repo_root / "backend" / "person2_intelligence")
    for path in (p1_src, p2_root):
        if path not in sys.path:
            sys.path.insert(0, path)
    return repo_root


ensure_repo_paths()

from .adapter import (
    CATEGORY_LABELS,
    ENTITY_LABEL_FRIENDLY,
    extraction_to_m2_payload,
    friendly_category,
)
from .explainer import ClauseExplainer, ExplanationResult
from .orchestrator import (
    FinClauseAnalysisResult,
    FinClauseSystemError,
    analyze_loan_agreement,
    create_engine,
)
from .pdf_highlighter import render_highlighted_page, render_page_thumbnail
from .validator import ValidationResult, validate_explanation
from .visualizations import build_chart_data

__all__ = [
    "CATEGORY_LABELS",
    "ENTITY_LABEL_FRIENDLY",
    "ClauseExplainer",
    "ExplanationResult",
    "FinClauseAnalysisResult",
    "FinClauseSystemError",
    "ValidationResult",
    "analyze_loan_agreement",
    "build_chart_data",
    "create_engine",
    "ensure_repo_paths",
    "extraction_to_m2_payload",
    "friendly_category",
    "render_highlighted_page",
    "render_page_thumbnail",
    "validate_explanation",
]
