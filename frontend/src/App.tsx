import { useEffect, useState } from "react";
import { analyzeAgreement, getDocumentAnalysis, getDocumentStatus, getPageImageUrl, type AnalysisJob } from "./api/client";
import { AnalysisDashboard } from "./components/AnalysisDashboard";
import { UploadPage } from "./components/UploadPage";
import type { AnalysisResponse } from "./types/analysis";

export function App() {
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [uploadingFilename, setUploadingFilename] = useState<string | null>(null);
  const [sourcePreview, setSourcePreview] = useState<{ clauseId: string; page: number } | null>(null);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") return;
    let cancelled = false;
    const poll = async () => {
      try {
        const current = await getDocumentStatus(job.document_id);
        if (cancelled) return;
        setJob(current);
        if (current.status === "completed") setAnalysis(await getDocumentAnalysis(job.document_id));
        if (current.status === "failed") setError(current.error || "Analysis failed. Please try again.");
      } catch {
        if (!cancelled) setJob(previous => previous ? { ...previous, stage: "Reconnecting to analysis job" } : previous);
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 1000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [job?.document_id, job?.status]);

  const handleAnalyze = async (params: { file: File; kfsFile: File | null; useOcr: boolean }) => {
    setIsLoading(true);
    setError(null);
    setUploadingFilename(params.file.name);
    try {
      const accepted = await analyzeAgreement(params);
      setJob(accepted);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to analyze this agreement.");
    } finally {
      setUploadingFilename(null);
      setIsLoading(false);
    }
  };

  if (analysis) {
    return (
      <AnalysisDashboard
        data={analysis}
        onReset={() => {
          setAnalysis(null);
          setJob(null);
          setError(null);
        }}
      />
    );
  }

  if (uploadingFilename && !job) {
    return <main className="fintech-status-shell"><section role="status" aria-live="polite" className="fintech-status-card">
      <div className="flex items-center gap-3"><div className="w-10 h-10 rounded-lg bg-slate-900 text-white flex items-center justify-center font-semibold">FC</div><div><h1 className="font-semibold text-slate-900">Sending your agreement</h1><p className="text-xs text-slate-500 truncate max-w-sm">{uploadingFilename}</p></div></div>
      <div className="mt-6 flex items-start gap-3"><div className="mt-0.5 h-4 w-4 rounded-full border-2 border-slate-300 border-t-slate-900 animate-spin"/><div><p className="text-sm font-medium text-slate-900">Uploading and checking the PDF</p><p className="text-xs text-slate-500 mt-1">The analysis status will appear as soon as the server accepts the document.</p></div></div>
    </section></main>;
  }

  if (job) {
    return <main className="fintech-status-shell"><section className="fintech-status-card">
      <div className="flex items-center gap-3"><div className="w-10 h-10 rounded-lg bg-slate-900 text-white flex items-center justify-center font-semibold">FC</div><div><h1 className="font-semibold text-slate-900">Agreement received</h1><p className="text-xs text-slate-500">{job.filename} · {job.total_pages} pages</p></div></div>
      {error ? <div className="mt-5 rounded-lg bg-rose-50 border border-rose-200 p-3 text-sm text-rose-800">{error}<button className="block mt-2 underline" onClick={() => { setJob(null); setError(null); }}>Upload another agreement</button></div> : <div className="mt-6"><div className="flex items-start gap-3"><div className="mt-0.5 h-4 w-4 rounded-full border-2 border-slate-300 border-t-slate-900 animate-spin"/><div className="min-w-0 flex-1"><div className="flex items-center justify-between gap-3"><p className="text-sm font-medium text-slate-900">{job.stage}</p><span className="text-sm font-semibold tabular-nums text-teal-300">{Math.round(Math.max(0, Math.min(1, job.progress || 0)) * 100)}%</span></div><p className="text-xs text-slate-500 mt-1">Current task: {job.stage}. Progress advances at completed analysis checkpoints; it is not a time estimate.</p></div></div>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-700" role="progressbar" aria-label="Analysis progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(Math.max(0, Math.min(1, job.progress || 0)) * 100)}><div className="h-full rounded-full bg-teal-400 transition-[width] duration-700 ease-out" style={{ width: `${Math.round(Math.max(0, Math.min(1, job.progress || 0)) * 100)}%` }} /></div>
      {(job.completed_stages || []).length > 0 && <ul className="mt-5 space-y-2 border-t border-slate-100 pt-4">{job.completed_stages!.map(stage => <li key={stage} className="flex items-center gap-2 text-xs text-emerald-800"><span aria-hidden="true">✓</span>{stage}</li>)}</ul>}
      {job.partial?.extraction_complete && <section className="mt-5 border-t border-slate-100 pt-4"><h2 className="text-sm font-semibold text-slate-900">Completed extraction</h2><p className="text-xs text-slate-500 mt-1">Read {job.partial.extracted_clauses} clauses and {job.partial.extracted_entities} financial details. Classification and cross-checks continue in the background.</p></section>}
      {(job.partial?.checked_findings?.length || 0) > 0 && <section className="mt-5 border-t border-slate-100 pt-4"><h2 className="text-sm font-semibold text-slate-900">Findings checked so far</h2><p className="text-xs text-slate-500 mt-1">These explanations have been checked against their source clauses. The full review is still running.</p><div className="mt-3 divide-y divide-slate-100">{job.partial!.checked_findings.map(item => <article key={item.clause_id} className="py-3"><div className="flex items-start justify-between gap-3"><div><h3 className="text-sm font-medium text-slate-900">{item.friendly_category} <span className="text-xs text-slate-500">· Page {item.page_number}</span></h3><p className="text-sm text-slate-700 mt-1">{item.explanation}</p><details className="mt-1"><summary className="cursor-pointer text-xs text-slate-500">Original clause</summary><p className="text-xs text-slate-600 mt-1">{item.original_text}</p></details></div><button className="text-xs text-blue-700 whitespace-nowrap" onClick={() => setSourcePreview({ clauseId: item.clause_id, page: item.page_number })}>View source</button></div></article>)}</div>
        {sourcePreview && <div className="mt-3 rounded-lg border border-slate-200 overflow-hidden"><div className="bg-slate-50 px-3 py-2 text-xs text-slate-600">Source page {sourcePreview.page}<button className="float-right text-slate-500" onClick={() => setSourcePreview(null)}>Close</button></div><img className="max-h-[560px] w-full object-contain bg-slate-100" src={getPageImageUrl(job.document_id, sourcePreview.page, { clauseId: sourcePreview.clauseId, zoom: 1.4 })} alt={`Page ${sourcePreview.page} with clause source`} /></div>}
      </section>}
      </div>}
    </section></main>;
  }

  return <UploadPage onAnalyze={handleAnalyze} isLoading={isLoading} error={error} />;
}

export default App;
