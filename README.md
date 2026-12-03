# FinClause

**An NLP-based system for detecting hidden charges, financial obligations, and contradictory conditions in personal loan agreements.**

FinClause reads a loan-agreement PDF, extracts its clauses and financial terms (interest rates, fees, penalties, foreclosure/prepayment charges, EMI, tenure, repayment and floating-rate conditions), categorizes them, flags potential inconsistencies and overlooked terms, generates validated plain-English explanations, and highlights every finding directly on the original PDF pages.

> FinClause organizes extracted terms and flags items for human review. Automated classifications, explanations, and contradiction checks are not legal advice or legally conclusive.

## Modules

| Module | Owner | Status | Location |
|---|---|---|---|
| PDF/OCR extraction, clause segmentation, financial entity extraction | Member 1 (Tanisha) | Implemented | [`backend/person1_extraction/`](backend/person1_extraction/README.md) |
| Clause classification, semantic retrieval, NLI contradiction detection | Member 2 (Umeka) | Implemented | [`backend/person2_intelligence/`](backend/person2_intelligence/README.md) |
| Integration adapter, explanation & validation, FastAPI backend, React frontend | Member 3 (Surabhi) | Implemented | [`backend/person3_integration/`](backend/person3_integration/__init__.py), [`frontend/`](frontend/package.json) |

## Prerequisites

- **Python 3.10–3.12** (Python 3.11 or 3.12 recommended; `.venv` in this repo uses Python 3.12.3)
- **Node.js 18+** and **npm** (for the React + Vite frontend)
- **Tesseract OCR** (optional, only required for scanned image PDFs):
  ```powershell
  winget install --id UB-Mannheim.TesseractOCR -e
  ```

## Installation

1. **Create and activate the Python virtual environment** (from `D:\FinClause`):
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

2. **(Optional) Cache Member 2 ML models** (`all-MiniLM-L6-v2` and `DeBERTa-v3-base-mnli-fever-anli`):
   ```powershell
   cd backend\person2_intelligence
   python -m scripts.verify_models --smoke-inference
   cd ..\..
   ```
   If the Hugging Face models are not cached locally, the backend automatically falls back to **Rule-Based Mode** and clearly indicates this in the UI.

3. **Install React frontend dependencies**:
   ```powershell
   cd frontend
   npm install
   cd ..
   ```

4. **Configure environment variables** (optional):
   ```powershell
   copy .env.example .env
   ```

## Running the Application

Start both servers in separate terminals from `D:\FinClause`:

**Terminal 1 — FastAPI Backend (`http://127.0.0.1:8000`):**
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.person3_integration.api:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — React + Vite Frontend (`http://localhost:5173`):**
```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173` in your browser, upload any loan agreement PDF (for example from `documents/`), and click **Analyze Agreement**.

## API Endpoints

- `GET /api/health` — Backend status, active analysis mode (`ml` or `rules`), classifier, NLI, and OCR availability
- `POST /api/analyze` — Multipart upload (`file`, optional `kfs_file`, `use_ocr`, `prefer_ml`); returns HTTP 202 with a durable document/job ID
- `GET /api/document/{document_id}/status` — Current queue/analysis stage and completion state
- `GET /api/document/{document_id}` — Retrieve stored analysis results for a processed document
- `GET /api/document/{document_id}/page/{page_number}` — Render a PDF page PNG (supports `?zoom=...&clause_id=...`)

Uploaded PDFs, job state, and completed results are persisted under `.finclause-data/` by default. Set
`FINCLAUSE_DATA_DIR` to move this private local data directory. Queued and interrupted jobs are resumed
when the API starts. Analysis uses one worker by default so cached spaCy/torch model instances are not
used concurrently; additional uploads are accepted and queued while a job is running.

## Running Tests

```powershell
# Member 3 integration + FastAPI + explanation/validation tests
.\.venv\Scripts\python.exe -m pytest backend\person3_integration\tests -q

# Member 1 extraction tests
cd backend\person1_extraction
..\..\.venv\Scripts\python.exe -m pytest -q -rs
cd ..\..

# Member 2 intelligence tests
cd backend\person2_intelligence
..\..\.venv\Scripts\python.exe -m pytest -q
cd ..\..
```

## License

MIT, see [LICENSE](LICENSE).
