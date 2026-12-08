"""Small durable SQLite-backed job/result store for local and single-host deployments."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any


class AnalysisJobStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            if os.name != "nt": self.root.chmod(0o700)
        except OSError:
            pass
        self.db_path = self.root / "jobs.sqlite3"
        self._initialize()
        try:
            if os.name != "nt": self.db_path.chmod(0o600)
        except OSError:
            pass

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                document_id TEXT PRIMARY KEY, filename TEXT NOT NULL, page_count INTEGER NOT NULL,
                pdf_path TEXT NOT NULL, kfs_path TEXT, use_ocr INTEGER NOT NULL, prefer_ml INTEGER,
                status TEXT NOT NULL, stage TEXT NOT NULL, progress REAL NOT NULL,
                error TEXT, error_detail TEXT, result_json TEXT, timings_json TEXT NOT NULL DEFAULT '{}',
                completed_stages_json TEXT NOT NULL DEFAULT '[]',
                partial_json TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            columns = {row[1] for row in db.execute("PRAGMA table_info(jobs)").fetchall()}
            if "completed_stages_json" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN completed_stages_json TEXT NOT NULL DEFAULT '[]'")
            if "partial_json" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN partial_json TEXT")
            if "error_detail" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN error_detail TEXT")
            db.execute("UPDATE jobs SET status='queued', stage='Queued for analysis', updated_at=CURRENT_TIMESTAMP WHERE status='processing'")

    def save_upload(self, document_id: str, filename: str, pdf: bytes, kfs: bytes | None) -> tuple[Path, Path | None]:
        pdf_path = self.root / f"{document_id}.pdf"
        pdf_tmp = pdf_path.with_suffix(".pdf.tmp")
        pdf_tmp.write_bytes(pdf)
        os.replace(pdf_tmp, pdf_path)
        try:
            if os.name != "nt": pdf_path.chmod(0o600)
        except OSError:
            pass
        kfs_path = None
        if kfs:
            kfs_path = self.root / f"{document_id}-kfs.pdf"
            tmp = kfs_path.with_suffix(".pdf.tmp")
            tmp.write_bytes(kfs)
            os.replace(tmp, kfs_path)
            try:
                if os.name != "nt": kfs_path.chmod(0o600)
            except OSError:
                pass
        return pdf_path, kfs_path

    def create(self, document_id: str, filename: str, page_count: int, pdf_path: Path,
               kfs_path: Path | None, use_ocr: bool, prefer_ml: bool | None) -> None:
        with self._connect() as db:
            db.execute("""INSERT INTO jobs(document_id,filename,page_count,pdf_path,kfs_path,use_ocr,prefer_ml,status,stage,progress)
                VALUES(?,?,?,?,?,?,?,'queued','Uploaded',0)""",
                (document_id, filename, page_count, str(pdf_path), str(kfs_path) if kfs_path else None,
                 int(use_ocr), None if prefer_ml is None else int(prefer_ml)))

    def update(self, document_id: str, *, status: str | None = None, stage: str | None = None,
               progress: float | None = None, error: str | None = None, error_detail: str | None = None,
               result: dict[str, Any] | None = None, timings: dict[str, float] | None = None,
               partial: dict[str, Any] | None = None) -> None:
        values, assignments = [], []
        for key, value in (("status", status), ("stage", stage), ("progress", progress), ("error", error),
                           ("error_detail", error_detail)):
            if value is not None:
                assignments.append(f"{key}=?"); values.append(value)
        if result is not None:
            assignments.append("result_json=?"); values.append(json.dumps(result, ensure_ascii=False))
        if timings is not None:
            assignments.append("timings_json=?"); values.append(json.dumps(timings))
        assignments.append("updated_at=CURRENT_TIMESTAMP")
        with self._connect() as db:
            previous = db.execute("SELECT stage,completed_stages_json,partial_json FROM jobs WHERE document_id=?", (document_id,)).fetchone()
            if partial is not None:
                merged_partial = json.loads(previous["partial_json"] or "{}") if previous else {}
                merged_partial.update(partial)
                assignments.append("partial_json=?")
                values.append(json.dumps(merged_partial, ensure_ascii=False))
            if stage is not None and previous is not None and previous["stage"] != stage:
                completed = json.loads(previous["completed_stages_json"] or "[]")
                if previous["stage"] not in {"Uploaded", "Queued for analysis", "Starting analysis"} and previous["stage"] not in completed:
                    completed.append(previous["stage"])
                    assignments.append("completed_stages_json=?")
                    values.append(json.dumps(completed))
            values.append(document_id)
            db.execute(f"UPDATE jobs SET {','.join(assignments)} WHERE document_id=?", values)

    def get(self, document_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE document_id=?", (document_id,)).fetchone()
        if row is None: return None
        item = dict(row)
        item["result"] = json.loads(item["result_json"]) if item.get("result_json") else None
        item["timings"] = json.loads(item.get("timings_json") or "{}")
        item["completed_stages"] = json.loads(item.get("completed_stages_json") or "[]")
        item["partial"] = json.loads(item["partial_json"]) if item.get("partial_json") else None
        return item

    def pending(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at").fetchall()
        return [dict(r) for r in rows]

    def processing_ids(self) -> list[str]:
        with self._connect() as db:
            return [r[0] for r in db.execute("SELECT document_id FROM jobs WHERE status='processing'").fetchall()]

    def claim(self, document_id: str) -> bool:
        with self._connect() as db:
            cur = db.execute("UPDATE jobs SET status='processing', stage='Starting analysis', updated_at=CURRENT_TIMESTAMP WHERE document_id=? AND status='queued'", (document_id,))
            return cur.rowcount == 1

    def retry(self, document_id: str) -> bool:
        """Queue a complete retry from the stored PDF, retaining any extracted evidence."""
        with self._connect() as db:
            cur = db.execute(
                """UPDATE jobs SET status='queued', stage='Queued for retry', progress=0,
                   error=NULL, error_detail=NULL, result_json=NULL, timings_json='{}',
                   completed_stages_json='[]', updated_at=CURRENT_TIMESTAMP
                   WHERE document_id=? AND status='failed'""",
                (document_id,),
            )
            return cur.rowcount == 1
