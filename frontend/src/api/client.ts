import type { AnalysisResponse, ExtractedClause, FinancialCondition, HealthResponse, PossibleContradiction } from "../types/analysis";

export interface AnalysisJob {
  document_id: string;
  filename: string;
  total_pages: number;
  status: "queued" | "processing" | "completed" | "failed";
  stage: string;
  completed_stages?: string[];
  progress: number;
  error?: string | null;
  error_detail?: string | null;
  timings?: Record<string, number>;
  partial?: {
    extraction_complete: boolean;
    extracted_clauses: number;
    extracted_entities: number;
    financial_conditions_processed: number;
    checked_findings: FinancialCondition[];
    possible_contradictions?: PossibleContradiction[];
    contradictions_complete: boolean;
  } | null;
}

export interface ExtractionSnapshot {
  document_id: string;
  filename: string;
  total_pages: number;
  extracted_clauses: number;
  extracted_entities: number;
  overview: Partial<AnalysisResponse["overview"]>;
  clauses: ExtractedClause[];
  entities: AnalysisResponse["entities"];
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") || "";

/**
 * Translate the borrower summary. With includeEvidence=false the long, collapsed source statements
 * stay in English so the visible summary comes back quickly; a second call with includeEvidence=true
 * reuses every string the backend already translated and only adds the source statements.
 */
export async function translateSummary(documentId: string, language: "hi" | "kn", sections: unknown[], signal?: AbortSignal, includeEvidence = true): Promise<any[]> {
  const res = await fetch(`${API_BASE}/api/document/${encodeURIComponent(documentId)}/translation`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ language, sections, include_evidence: includeEvidence }), signal,
  });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return (await res.json()).sections;
}

async function extractErrorMessage(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: unknown; message?: string };
    if (typeof data.detail === "string") return data.detail;
    if (typeof data.message === "string") return data.message;
  } catch {
    // Ignore non-JSON error bodies
  }
  return `Request failed (${res.status}). Please verify the backend server is running and try again.`;
}

export async function checkHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/api/health`);
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }
  return (await res.json()) as HealthResponse;
}

export async function analyzeAgreement(params: {
  file: File;
  kfsFile?: File | null;
  useOcr?: boolean;
}): Promise<AnalysisJob> {
  const form = new FormData();
  form.append("file", params.file);
  if (params.kfsFile) {
    form.append("kfs_file", params.kfsFile);
  }
  form.append("use_ocr", String(params.useOcr ?? true));

  const res = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }
  return (await res.json()) as AnalysisJob;
}

export async function getDocumentStatus(documentId: string): Promise<AnalysisJob> {
  const res = await fetch(`${API_BASE}/api/document/${encodeURIComponent(documentId)}/status`);
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return (await res.json()) as AnalysisJob;
}

export async function retryDocumentAnalysis(documentId: string): Promise<AnalysisJob> {
  const res = await fetch(`${API_BASE}/api/document/${encodeURIComponent(documentId)}/retry`, { method: "POST" });
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return (await res.json()) as AnalysisJob;
}

export async function getDocumentExtraction(documentId: string): Promise<ExtractionSnapshot> {
  const res = await fetch(`${API_BASE}/api/document/${encodeURIComponent(documentId)}/extraction`);
  if (res.status === 202) throw new Error("Extraction is not ready yet.");
  if (!res.ok) throw new Error(await extractErrorMessage(res));
  return (await res.json()) as ExtractionSnapshot;
}

export async function getDocumentAnalysis(documentId: string): Promise<AnalysisResponse> {
  const res = await fetch(`${API_BASE}/api/document/${encodeURIComponent(documentId)}`);
  if (res.status === 202) throw new Error("Final analysis is still being saved.");
  if (!res.ok) {
    throw new Error(await extractErrorMessage(res));
  }
  return (await res.json()) as AnalysisResponse;
}

export function getPageImageUrl(
  documentId: string,
  pageNumber: number,
  options?: { zoom?: number; clauseId?: string | null; highlight?: boolean }
): string {
  const params = new URLSearchParams();
  params.set("zoom", String(options?.zoom ?? 1.8));
  if (options?.clauseId) {
    params.set("clause_id", options.clauseId);
  }
  if (options?.highlight) {
    params.set("highlight", "true");
  }
  return `${API_BASE}/api/document/${encodeURIComponent(documentId)}/page/${pageNumber}?${params.toString()}`;
}
