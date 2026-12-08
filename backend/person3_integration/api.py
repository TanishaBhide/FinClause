"""FastAPI REST API exposing FinClause Member 1 + Member 2 + Member 3 pipeline to React."""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, Body
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
import pymupdf

from finclause_extraction import ExtractionConfig
from finclause_extraction.pdf.ocr import OCRUnavailableError, check_tesseract

from .explainer import ClauseExplainer
from .orchestrator import (
    REPO_ROOT,
    FinClauseSystemError,
    analyze_loan_agreement,
    create_engine,
    env_bool,
    resolve_cache_dir,
)
from .pdf_highlighter import render_highlighted_page, render_page_thumbnail
from .jobs import AnalysisJobStore
from .translation import TranslationError, provider_status, translate_sections

load_dotenv(REPO_ROOT / ".env", override=False)
load_dotenv(REPO_ROOT / "backend" / ".env", override=False)

log = logging.getLogger("finclause.api")


class _ModelRegistry:
    """Lazy singleton cache for Member 2 engines (ML and rules) and explainer."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._engines: dict[bool, tuple[Any, list[str]]] = {}
        self._explainers: dict[bool, ClauseExplainer] = {}

    def get_engine(self, prefer_ml: bool) -> tuple[Any, list[str]]:
        with self._lock:
            if prefer_ml not in self._engines:
                self._engines[prefer_ml] = create_engine(prefer_ml=prefer_ml)
            return self._engines[prefer_ml]

    def get_explainer(self, prefer_ml: bool) -> ClauseExplainer:
        engine, _ = self.get_engine(prefer_ml)
        with self._lock:
            if prefer_ml not in self._explainers:
                self._explainers[prefer_ml] = ClauseExplainer(
                    use_flan_t5=env_bool("FINCLAUSE_USE_FLAN_T5", False),
                    local_files_only=env_bool("FINCLAUSE_LOCAL_FILES_ONLY", True),
                    cache_dir=str(resolve_cache_dir()),
                    nli_predictor=engine.nli,
                )
            return self._explainers[prefer_ml]


_REGISTRY = _ModelRegistry()
_EXECUTOR = ThreadPoolExecutor(max_workers=max(1, int(os.environ.get("FINCLAUSE_ANALYSIS_WORKERS", "1"))),
                               thread_name_prefix="finclause-analysis")


def _parse_cors_origins() -> list[str]:
    raw = os.environ.get(
        "FINCLAUSE_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    )
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


def create_app() -> FastAPI:
    app = FastAPI(
        title="FinClause API",
        version="1.0.0",
        description="REST API integrating Member 1 PDF extraction, Member 2 financial intelligence, and Member 3 explanations/validation.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    data_root = Path(os.environ.get("FINCLAUSE_DATA_DIR", str(REPO_ROOT / ".finclause-data"))).resolve()
    jobs = AnalysisJobStore(data_root)
    app.state.jobs = jobs

    def run_job(job: dict[str, Any]) -> None:
        doc_id = job["document_id"]
        if not jobs.claim(doc_id):
            return
        started = time.perf_counter()
        jobs.update(doc_id, status="processing", stage="Loading reusable analysis models")
        timings: dict[str, float] = dict(job.get("timings") or {})
        def on_progress(stage: str, fraction: float) -> None:
            # Values are pipeline checkpoints emitted when real stages start or finish,
            # not elapsed-time estimates. Keep the stored percentage monotonic.
            visible = stage
            jobs.update(doc_id, status="processing", stage=visible,
                        progress=max(0.0, min(1.0, fraction)))
        try:
            pdf_bytes = Path(job["pdf_path"]).read_bytes()
            kfs_bytes = Path(job["kfs_path"]).read_bytes() if job.get("kfs_path") else None
            prefer_ml = env_bool("FINCLAUSE_PREFER_ML", True) if job.get("prefer_ml") is None else bool(job["prefer_ml"])
            cfg = ExtractionConfig(use_ocr=bool(job["use_ocr"]), include_words=False)
            t = time.perf_counter(); engine, engine_notices = _REGISTRY.get_engine(prefer_ml); timings["model_load_or_reuse_seconds"] = time.perf_counter() - t
            explainer = _REGISTRY.get_explainer(prefer_ml)
            def on_partial(partial: dict[str, Any]) -> None:
                jobs.update(doc_id, partial=partial)
            result = analyze_loan_agreement(pdf_bytes, filename=job["filename"], use_ocr=bool(job["use_ocr"]),
                kfs_pdf_bytes=kfs_bytes, engine=engine, explainer=explainer, extraction_config=cfg,
                progress_callback=on_progress, document_id=doc_id, partial_callback=on_partial)
            for note in engine_notices:
                if note not in result.notices: result.notices.append(note)
            timings.update(result.performance_timings)
            timings["model_load_or_reuse_seconds"] = round(timings["model_load_or_reuse_seconds"], 4)
            timings["total_analysis_seconds"] = time.perf_counter() - started
            payload = result.to_api_dict()
            payload["performance_timings"] = timings
            jobs.update(doc_id, status="completed", stage="Completed", progress=1.0,
                        result=payload, timings=timings)
            log.info("Analysis %s completed: %s", doc_id, timings)
        except FinClauseSystemError as exc:
            timings["total_analysis_seconds"] = time.perf_counter() - started
            current = jobs.get(doc_id) or {}
            jobs.update(doc_id, status="failed", stage="Failed", error=exc.message,
                        error_detail=f"{current.get('stage', 'Analysis')}: {exc.detail or exc.message}", timings=timings)
        except Exception as exc:
            log.exception("Background analysis failed for %s", doc_id)
            timings["total_analysis_seconds"] = time.perf_counter() - started
            current = jobs.get(doc_id) or {}
            jobs.update(doc_id, status="failed", stage="Failed",
                        error="Analysis failed unexpectedly. Your extracted information has been saved. Please retry or contact support.",
                        error_detail=f"{current.get('stage', 'Analysis')}: {exc.__class__.__name__}: {exc}", timings=timings)

    def enqueue(job: dict[str, Any]) -> None:
        _EXECUTOR.submit(run_job, job)

    @app.on_event("startup")
    async def recover_jobs() -> None:
        for pending in jobs.pending(): enqueue(pending)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        prefer_ml = env_bool("FINCLAUSE_PREFER_ML", True)
        engine, notices = await run_in_threadpool(_REGISTRY.get_engine, prefer_ml)
        ocr_available = False
        tesseract_version: Optional[str] = None
        try:
            tesseract_version = check_tesseract(ExtractionConfig())
            ocr_available = True
        except OCRUnavailableError:
            ocr_available = False

        return {
            "status": "ok",
            "analysis_mode": engine.mode,
            "classifier_used": str(getattr(engine.classifier, "method", "keyword")),
            "nli_available": engine.nli is not None,
            "ocr_available": ocr_available,
            "tesseract_version": tesseract_version,
            "translation": provider_status(),
            "notices": notices,
        }

    @app.post("/api/analyze")
    async def analyze(
        file: UploadFile = File(...),
        kfs_file: Optional[UploadFile] = File(default=None),
        use_ocr: bool = Form(default=True),
        prefer_ml: Optional[bool] = Form(default=None),
    ) -> JSONResponse:
        request_started = time.perf_counter()
        max_mb = max(1, int(os.environ.get("FINCLAUSE_MAX_UPLOAD_MB", "25")))
        max_bytes = max_mb * 1024 * 1024

        pdf_bytes = await file.read(max_bytes + 1)
        if not pdf_bytes:
            raise HTTPException(status_code=400, detail="The uploaded file is empty. Please upload a valid PDF.")
        if len(pdf_bytes) > max_bytes:
            raise HTTPException(status_code=413, detail=f"File exceeds the {max_mb} MB upload limit.")

        filename = Path(file.filename or "loan_agreement.pdf").name
        if not filename.lower().endswith(".pdf") and b"%PDF-" not in pdf_bytes[:1024]:
            raise HTTPException(status_code=400, detail="Unsupported file type. Please upload a PDF (.pdf) document.")
        try:
            with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf_doc:
                if pdf_doc.needs_pass: raise HTTPException(status_code=422, detail="Password-protected PDFs are not supported. Upload an unlocked copy.")
                if pdf_doc.page_count < 1: raise HTTPException(status_code=422, detail="The uploaded PDF contains no pages.")
                page_count = pdf_doc.page_count
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=422, detail="The uploaded file is not a valid or readable PDF.") from exc

        kfs_bytes: Optional[bytes] = None
        if kfs_file is not None and kfs_file.filename:
            kfs_bytes = await kfs_file.read(max_bytes + 1)
            if kfs_bytes and len(kfs_bytes) > max_bytes:
                raise HTTPException(status_code=413, detail=f"KFS file exceeds the {max_mb} MB upload limit.")
            if not kfs_bytes:
                kfs_bytes = None
        if kfs_bytes:
            try:
                with pymupdf.open(stream=kfs_bytes, filetype="pdf") as kfs_doc:
                    if kfs_doc.needs_pass or kfs_doc.page_count < 1: raise ValueError("invalid KFS PDF")
            except Exception as exc:
                raise HTTPException(status_code=400, detail="The accompanying KFS must be a readable, unlocked PDF.") from exc

        document_id = "doc_" + uuid.uuid4().hex
        pdf_path, kfs_path = jobs.save_upload(document_id, filename, pdf_bytes, kfs_bytes)
        jobs.create(document_id, filename, page_count, pdf_path, kfs_path, use_ocr, prefer_ml)
        jobs.update(document_id, timings={"upload_acceptance_seconds": round(time.perf_counter() - request_started, 4)})
        job = jobs.get(document_id)
        assert job is not None
        enqueue(job)
        log.info("Accepted upload %s (%d pages, %d bytes)", document_id, page_count, len(pdf_bytes))
        log.info("Upload acknowledged for %s in %.4fs", document_id, time.perf_counter() - request_started)
        return JSONResponse(status_code=202, content={"document_id": document_id, "filename": filename,
            "total_pages": page_count, "status": "queued", "stage": "Uploaded"})

    @app.get("/api/document/{document_id}/status")
    async def get_document_status(document_id: str) -> dict[str, Any]:
        job = jobs.get(document_id)
        if job is None: raise HTTPException(status_code=404, detail="Document job not found.")
        partial = job["partial"] or {}
        # Keep frequent polling small. Full extracted clauses, entities and contradiction
        # evidence are fetched once from their dedicated/result endpoints.
        status_partial = {key: value for key, value in partial.items()
                          if key not in {"extracted_clause_items", "extracted_entity_items", "possible_contradictions"}}
        stage = job["stage"]
        if job["status"] == "queued":
            # Documents are analysed one at a time; say why this one is still at 0% instead of looking stuck.
            ahead = sum(1 for j in jobs.pending() if j["created_at"] < job["created_at"] and j["document_id"] != document_id)
            running = 1 if jobs.processing_ids() else 0
            if ahead + running:
                stage = f"Waiting for {ahead + running} earlier document(s) to finish analysing; this one starts next" \
                    if ahead == 0 else f"Waiting in queue: {ahead + running} document(s) ahead of this one"
        return {"document_id": document_id, "filename": job["filename"], "total_pages": job["page_count"],
                "status": job["status"], "stage": stage, "progress": job["progress"],
                "completed_stages": job["completed_stages"], "partial": status_partial,
                "error": job["error"], "error_detail": job.get("error_detail"), "timings": job["timings"],
                "created_at": job["created_at"], "updated_at": job["updated_at"]}

    @app.post("/api/document/{document_id}/retry")
    async def retry_document_analysis(document_id: str) -> JSONResponse:
        if not jobs.retry(document_id):
            job = jobs.get(document_id)
            if job is None:
                raise HTTPException(status_code=404, detail="Document job not found.")
            raise HTTPException(status_code=409, detail="Only failed analyses can be retried.")
        job = jobs.get(document_id)
        assert job is not None
        enqueue(job)
        return JSONResponse(status_code=202, content={
            "document_id": job["document_id"], "filename": job["filename"],
            "total_pages": job["page_count"], "status": job["status"],
            "stage": job["stage"], "progress": job["progress"],
            "completed_stages": job["completed_stages"],
        })

    @app.get("/api/document/{document_id}/extraction")
    async def get_document_extraction(document_id: str) -> JSONResponse:
        job = jobs.get(document_id)
        if job is None: raise HTTPException(status_code=404, detail="Document extraction not found.")
        partial = job["partial"] or {}
        if not partial.get("extraction_complete"):
            return JSONResponse(status_code=202, content={"document_id": document_id, "status": job["status"], "stage": job["stage"]})
        return JSONResponse(content={
            "document_id": document_id,
            "filename": job["filename"],
            "total_pages": job["page_count"],
            "extracted_clauses": partial.get("extracted_clauses", 0),
            "extracted_entities": partial.get("extracted_entities", 0),
            "overview": partial.get("overview", {}),
            "clauses": partial.get("extracted_clause_items", []),
            "entities": partial.get("extracted_entity_items", []),
        })

    @app.get("/api/document/{document_id}")
    async def get_document(document_id: str) -> JSONResponse:
        job = jobs.get(document_id)
        if job is None: raise HTTPException(status_code=404, detail="Document analysis not found.")
        if job["status"] == "failed": raise HTTPException(status_code=422, detail=job["error"] or "Analysis failed.")
        if job["status"] != "completed":
            return JSONResponse(status_code=202, content={"document_id": document_id, "status": job["status"], "stage": job["stage"]})
        return JSONResponse(content=job["result"])

    @app.post("/api/document/{document_id}/translation")
    async def translate_document_summary(document_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        job = jobs.get(document_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        language = payload.get("language")
        sections = payload.get("sections")
        if language not in {"hi", "kn"} or not isinstance(sections, list):
            raise HTTPException(status_code=400, detail="A supported language and summary sections are required.")
        try:
            include_evidence = payload.get("include_evidence", True) is not False
            translated = await run_in_threadpool(translate_sections, document_id, language, sections, include_evidence)
            return {"language": language, "sections": translated}
        except TranslationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/document/{document_id}/page/{page_number}")
    async def get_document_page(
        document_id: str,
        page_number: int,
        zoom: float = Query(default=1.8, ge=0.5, le=3.0),
        clause_id: Optional[str] = Query(default=None),
        highlight: bool = Query(default=False),
    ) -> Response:
        job = jobs.get(document_id)
        if job is None: raise HTTPException(status_code=404, detail="Document not found.")
        if not 1 <= page_number <= job["page_count"]:
            raise HTTPException(status_code=404, detail=f"Page {page_number} does not exist (1..{job['page_count']}).")
        result = job["result"] if job["status"] == "completed" else None
        partial = job["partial"] or {}
        pdf_bytes = Path(job["pdf_path"]).read_bytes()

        def _render() -> bytes:
            if clause_id or highlight:
                target = None
                if clause_id:
                    source_clauses = [*(result["conditions"] or []), *(result.get("extracted_clauses", []) or [])] if result else [
                        *(partial.get("checked_findings", []) or []),
                        *(partial.get("extracted_clause_items", []) or []),
                    ]
                    target = next(
                        (c for c in source_clauses if c["clause_id"] == clause_id),
                        None,
                    )
                if target is not None:
                    png, _ = render_highlighted_page(
                        pdf_bytes,
                        page_number,
                        clause_source_locations=target.get("source_locations"),
                        entity_bboxes=target.get("entity_bboxes"),
                        fallback_search_text=target.get("cleaned_text"),
                        zoom=zoom,
                    )
                    return png
            return render_page_thumbnail(pdf_bytes, page_number, zoom=zoom)

        png_bytes = await run_in_threadpool(_render)
        return Response(content=png_bytes, media_type="image/png", headers={"Cache-Control": "no-store"})

    return app


app = create_app()
