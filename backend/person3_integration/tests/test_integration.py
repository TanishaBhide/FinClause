"""End-to-end integration tests for Member 3 (Adapter, Explainer, Validator, Charts, Highlighter, FastAPI)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from finclause_extraction import analyze_pdf_bytes
from finclause_extraction.samples import SYNTHETIC_AGREEMENT, build_pdf

from person3_integration.adapter import extraction_to_m2_payload
from person3_integration.api import create_app
from person3_integration.explainer import ClauseExplainer
from person3_integration.orchestrator import analyze_loan_agreement, create_engine
from person3_integration.pdf_highlighter import render_highlighted_page
from person3_integration.validator import validate_explanation
from person3_integration.visualizations import build_chart_data
from person3_integration.jobs import AnalysisJobStore


def _sample_pdf_bytes() -> bytes:
    return build_pdf(None, SYNTHETIC_AGREEMENT, footer_page_numbers=True)


def test_adapter_converts_member1_to_member2_contract() -> None:
    pdf_bytes = _sample_pdf_bytes()
    m1_res = analyze_pdf_bytes(pdf_bytes, filename="synthetic_loan.pdf", use_ocr=False)
    assert m1_res.extraction_status == "success"

    payload = extraction_to_m2_payload(m1_res)
    assert payload["document_id"] == m1_res.document_id
    assert payload["document_name"] == "synthetic_loan.pdf"
    assert len(payload["clauses"]) > 0
    for c in payload["clauses"]:
        assert isinstance(c["page_number"], int) and c["page_number"] >= 1
        assert isinstance(c["text"], str) and c["text"].strip()
        for ent in c.get("entities", []):
            assert ent["type"]
            assert ent["value"] is not None


def test_explanation_and_validation_preserve_facts() -> None:
    original = (
        "A processing fee of 2% of the loan amount plus applicable GST shall be charged "
        "and is non-refundable, except if cancelled within 14 days."
    )
    explainer = ClauseExplainer(use_flan_t5=False, use_llm_api=False)
    res = explainer.explain(original, validate_with_nli=False)
    assert res.validation.is_verified
    assert "2%" in res.explanation

    # Altered percentage must be flagged as Needs Review
    bad_val = validate_explanation(original, "A processing fee of 5% applies.")
    assert not bad_val.is_verified
    assert bad_val.status == "Needs Review"
    assert not bad_val.checks["percentages_preserved"]

    # Missing exception must be flagged as Needs Review
    missing_exc = validate_explanation(
        original,
        "A processing fee of 2% of the loan amount plus GST will be charged.",
    )
    assert not missing_exc.is_verified
    assert missing_exc.status == "Needs Review"


def test_validation_with_mock_nli_flags_contradiction() -> None:
    class MockNLI:
        def predict_pairs(self, pairs):
            return [
                {
                    "label": "CONTRADICTION",
                    "probabilities": {"ENTAILMENT": 0.05, "NEUTRAL": 0.10, "CONTRADICTION": 0.85},
                }
                for _ in pairs
            ]

    val = validate_explanation(
        "No prepayment fee applies after 12 months.",
        "A prepayment fee applies after 12 months.",
        nli_predictor=MockNLI(),
    )
    assert not val.is_verified
    assert val.nli_label == "CONTRADICTION"
    assert not val.checks["nli_consistent"]


def test_end_to_end_orchestrator_and_missing_model_fallback(tmp_path: Path) -> None:
    # Point cache_dir at an empty temp dir so ML weights are absent -> must gracefully fall back to rules
    engine, notices = create_engine(prefer_ml=True, local_files_only=True, cache_dir=tmp_path / "empty_cache")
    assert engine.mode == "rules"
    assert any("Rule-based" in n or "not cached" in n for n in notices)

    pdf_bytes = _sample_pdf_bytes()
    result = analyze_loan_agreement(pdf_bytes, filename="synthetic.pdf", use_ocr=False, engine=engine)
    assert result.overview["financial_conditions_count"] > 0
    assert result.overview["loan_amount"] is not None
    assert result.overview["interest_rate"] is not None
    assert len(result.conditions) > 0
    assert len(result.charts["category_distribution"]) > 0

    first = result.conditions[0]
    png, highlighted = render_highlighted_page(
        pdf_bytes,
        first["page_number"],
        clause_source_locations=first["source_locations"],
        entity_bboxes=first["entity_bboxes"],
        fallback_search_text=first["cleaned_text"],
    )
    assert png.startswith(b"\x89PNG")
    assert highlighted is True


def test_charts_do_not_fabricate_empty_data() -> None:
    charts = build_chart_data([], [])
    assert charts == {
        "category_distribution": [],
        "monetary_charges": [],
        "percentage_rates": [],
    }


def test_job_store_recovers_interrupted_upload_after_restart(tmp_path: Path) -> None:
    pdf_bytes = _sample_pdf_bytes()
    store = AnalysisJobStore(tmp_path / "durable")
    doc_id = "doc_restart_case"
    pdf_path, _ = store.save_upload(doc_id, "agreement.pdf", pdf_bytes, None)
    store.create(doc_id, "agreement.pdf", 2, pdf_path, None, False, False)
    store.update(doc_id, status="processing", stage="Classifying clauses")

    restarted = AnalysisJobStore(tmp_path / "durable")
    job = restarted.get(doc_id)
    assert job["status"] == "queued"
    assert job["document_id"] in {item["document_id"] for item in restarted.pending()}
    assert Path(job["pdf_path"]).read_bytes() == pdf_bytes


def test_extraction_snapshot_is_persisted_and_status_poll_stays_compact(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FINCLAUSE_DATA_DIR", str(tmp_path / "snapshot-data"))
    app = create_app()
    store = app.state.jobs
    doc_id = "doc_extraction_snapshot"
    pdf_path, _ = store.save_upload(doc_id, "agreement.pdf", b"%PDF-snapshot", None)
    store.create(doc_id, "agreement.pdf", 1, pdf_path, None, False, False)
    clauses = [{"clause_id": "C1", "original_text": "Fee applies.", "cleaned_text": "Fee applies.",
                "simplified_text": "A fee applies.", "page_number": 1, "page_numbers": [1],
                "source_locations": [], "entity_bboxes": []}]
    entities = [{"entity_id": "E1", "label": "PROCESSING_FEE", "friendly_label": "Processing fee",
                 "surface_text": "₹500", "normalized_value": "INR 500", "numeric_value": 500,
                 "unit": "INR", "currency": "INR", "clause_id": "C1", "page_number": 1, "bboxes": []}]
    store.update(doc_id, status="processing", stage="Classifying clauses", progress=0.35,
                 partial={"extraction_complete": True, "extracted_clauses": 1, "extracted_entities": 1,
                          "extracted_clause_items": clauses, "extracted_entity_items": entities,
                          "overview": {"loan_amount": "INR 100000"}})
    store.update(doc_id, progress=0.55, partial={"financial_conditions_processed": 0})
    client = TestClient(app)
    status = client.get(f"/api/document/{doc_id}/status").json()
    assert status["progress"] == 0.55
    assert status["partial"]["extraction_complete"] is True
    assert "extracted_clause_items" not in status["partial"]
    snapshot = client.get(f"/api/document/{doc_id}/extraction").json()
    assert snapshot["clauses"] == clauses
    assert snapshot["entities"] == entities
    assert snapshot["overview"]["loan_amount"] == "INR 100000"
    store.update(doc_id, status="failed", stage="Failed", error="Model failure",
                 error_detail="Checking potential contradictions: model failure")
    assert store.retry(doc_id) is True
    retried = store.get(doc_id)
    assert retried["status"] == "queued" and retried["progress"] == 0
    assert retried["partial"]["extracted_clause_items"] == clauses
    assert retried["error"] is None and retried["error_detail"] is None


def test_fastapi_endpoints_end_to_end(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("FINCLAUSE_CACHE_DIR", str(tmp_path / "empty_cache"))
    monkeypatch.setenv("FINCLAUSE_PREFER_ML", "false")
    monkeypatch.setenv("FINCLAUSE_DATA_DIR", str(tmp_path / "analysis-data"))
    app = create_app()
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Empty upload -> 400
    bad_empty = client.post("/api/analyze", files={"file": ("empty.pdf", b"", "application/pdf")})
    assert bad_empty.status_code == 400

    # Corrupt PDF -> 422
    bad_pdf = client.post("/api/analyze", files={"file": ("bad.pdf", b"not a pdf", "application/pdf")})
    assert bad_pdf.status_code == 422

    # Upload is acknowledged before background analysis finishes.
    pdf_bytes = _sample_pdf_bytes()
    resp = client.post(
        "/api/analyze",
        files={"file": ("synthetic_loan.pdf", pdf_bytes, "application/pdf")},
        data={"use_ocr": "false", "prefer_ml": "false"},
    )
    assert resp.status_code == 202
    doc_id = resp.json()["document_id"]
    second_resp = client.post(
        "/api/analyze",
        files={"file": ("second_synthetic_loan.pdf", _sample_pdf_bytes(), "application/pdf")},
        data={"use_ocr": "false", "prefer_ml": "false"},
    )
    assert second_resp.status_code == 202
    second_id = second_resp.json()["document_id"]
    assert second_id != doc_id
    deadline = time.time() + 120
    while time.time() < deadline:
        status = client.get(f"/api/document/{doc_id}/status").json()
        if status["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)
    assert status["status"] == "completed", status
    assert status["progress"] == 1.0
    assert "Potential contradiction checks complete" in status["completed_stages"]
    assert status["partial"]["extraction_complete"] is True
    assert status["partial"]["contradictions_complete"] is True
    data = client.get(f"/api/document/{doc_id}").json()
    second_deadline = time.time() + 120
    while time.time() < second_deadline:
        second_status = client.get(f"/api/document/{second_id}/status").json()
        if second_status["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)
    assert second_status["status"] == "completed", second_status
    assert data["total_pages"] == 2
    assert data["analysis_mode"] == "rules"
    assert len(data["conditions"]) > 0

    # Stored retrieval
    stored = client.get(f"/api/document/{doc_id}")
    assert stored.status_code == 200
    assert stored.json()["document_id"] == doc_id

    # Page rendering with clause highlighting
    cid = data["conditions"][0]["clause_id"]
    pno = data["conditions"][0]["page_number"]
    page_resp = client.get(f"/api/document/{doc_id}/page/{pno}?clause_id={cid}")
    assert page_resp.status_code == 200
    assert page_resp.headers["content-type"] == "image/png"
    assert page_resp.content.startswith(b"\x89PNG")

    # Persisted result and source PDF are retrievable through a fresh app/store instance.
    restarted = TestClient(create_app())
    with restarted:
        assert restarted.get(f"/api/document/{doc_id}").json()["document_id"] == doc_id

    # Unknown document -> 404
    assert client.get("/api/document/nonexistent").status_code == 404
    assert client.get(f"/api/document/{doc_id}/page/999").status_code == 404


def test_kfs_upload_and_comparison(monkeypatch, tmp_path: Path) -> None:
    from finclause_extraction.demo_documents import DEMO_DOCUMENTS

    monkeypatch.setenv("FINCLAUSE_CACHE_DIR", str(tmp_path / "empty_cache"))
    monkeypatch.setenv("FINCLAUSE_PREFER_ML", "false")
    monkeypatch.setenv("FINCLAUSE_DATA_DIR", str(tmp_path / "analysis-data"))
    app = create_app()
    client = TestClient(app)

    loan_pdf = DEMO_DOCUMENTS["northwind_bank_personal_loan_agreement"].build(scanned=False)
    kfs_pdf = DEMO_DOCUMENTS["sahyadri_finance_key_fact_statement"].build(scanned=False)

    resp = client.post(
        "/api/analyze",
        files={
            "file": ("loan.pdf", loan_pdf, "application/pdf"),
            "kfs_file": ("kfs.pdf", kfs_pdf, "application/pdf"),
        },
        data={"use_ocr": "false", "prefer_ml": "false"},
    )
    assert resp.status_code == 202
    doc_id = resp.json()["document_id"]
    deadline = time.time() + 120
    while time.time() < deadline:
        status = client.get(f"/api/document/{doc_id}/status").json()
        if status["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)
    assert status["status"] == "completed", status
    data = client.get(f"/api/document/{doc_id}").json()
    assert len(data["conditions"]) > 0
    assert any(c.get("disclosure_status") != "NOT_ASSESSED" for c in data["conditions"])

