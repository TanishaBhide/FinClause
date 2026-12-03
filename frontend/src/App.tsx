import { useEffect, useState } from "react";
import { analyzeAgreement, getDocumentAnalysis, getDocumentStatus, retryDocumentAnalysis, type AnalysisJob } from "./api/client";
import { AnalysisDashboard } from "./components/AnalysisDashboard";
import { UploadPage } from "./components/UploadPage";
import type { AnalysisResponse } from "./types/analysis";

export function App() {
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [uploadingFilename, setUploadingFilename] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);

  useEffect(() => {
    const documentId = new URLSearchParams(window.location.search).get("documentId");
    if (!documentId) return;
    let cancelled = false;
    setIsLoading(true);
    void getDocumentAnalysis(documentId)
      .then(result => { if (!cancelled) { setAnalysis(result); setError(null); } })
      .catch(err => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to retrieve this agreement."); })
      .finally(() => { if (!cancelled) setIsLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!job || job.status === "failed" || error) return;
    let cancelled = false;
    let polling = false;
    let resultFetchFailures = 0;
    const poll = async () => {
      if (polling) return;
      polling = true;
      try {
        const current = await getDocumentStatus(job.document_id);
        if (cancelled) return;
        setJob(current);
        if (current.status === "completed") {
          try {
            const result = await getDocumentAnalysis(job.document_id);
            if (!cancelled) {
              resultFetchFailures = 0;
              setAnalysis(result);
              setError(null);
            }
          } catch {
            if (!cancelled) {
              setJob(previous => previous ? { ...previous, stage: "Retrieving the saved analysis results" } : previous);
              resultFetchFailures += 1;
              if (resultFetchFailures >= 5) setError("Analysis completed, but the saved results could not be retrieved. Please try opening this agreement again.");
            }
          }
        }
        if (current.status === "failed") setError(current.error || "Analysis failed. Please try again.");
      } catch {
        if (!cancelled) setJob(previous => previous ? { ...previous, stage: "Reconnecting to analysis job" } : previous);
      } finally {
        polling = false;
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 1200);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [job?.document_id, job?.status, error]);

  const handleAnalyze = async (params: { file: File; kfsFile: File | null; useOcr: boolean }) => {
    window.history.replaceState({}, "", window.location.pathname);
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

  const handleRetry = async () => {
    if (!job || retrying) return;
    setRetrying(true);
    setError(null);
    try {
      setJob(await retryDocumentAnalysis(job.document_id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to retry this analysis.");
    } finally {
      setRetrying(false);
    }
  };

  if (analysis) {
    return <AnalysisDashboard data={analysis} onReset={() => {
      setAnalysis(null);
      setJob(null);
      setError(null);
      window.history.replaceState({}, "", window.location.pathname);
    }} />;
  }

  if (uploadingFilename && !job) {
    return <main className="fintech-status-shell"><section role="status" aria-live="polite" className="fintech-status-card">
      <div className="flex items-center gap-3"><div className="w-10 h-10 rounded-lg bg-slate-900 text-white flex items-center justify-center font-semibold">FC</div><div><h1 className="font-semibold text-slate-900">Sending your agreement</h1><p className="text-xs text-slate-500 truncate max-w-sm">{uploadingFilename}</p></div></div>
      <div className="mt-6 flex items-start gap-3"><div className="mt-0.5 h-4 w-4 rounded-full border-2 border-slate-300 border-t-slate-900 animate-spin"/><div><p className="text-sm font-medium text-slate-900">Uploading and checking the PDF</p><p className="text-xs text-slate-500 mt-1">The analysis status will appear as soon as the server accepts the document.</p></div></div>
    </section></main>;
  }

  if (isLoading && !job && !uploadingFilename) {
    return <main className="fintech-status-shell"><section role="status" aria-live="polite" className="fintech-status-card"><div className="flex items-center gap-3"><div className="w-10 h-10 rounded-lg bg-slate-900 text-white flex items-center justify-center font-semibold">FC</div><div><h1 className="font-semibold text-slate-900">Opening your agreement</h1><p className="text-xs text-slate-500">Retrieving its saved analysis and source pages…</p></div></div></section></main>;
  }

  if (job) {
    const progressPercent = Math.round(Math.max(0, Math.min(1, job.progress || 0)) * 100);

    return <main className="fintech-status-shell"><section className="fintech-status-card">
      <div className="flex items-center gap-3"><div className="w-10 h-10 rounded-lg bg-slate-900 text-white flex items-center justify-center font-semibold">FC</div><div><h1 className="font-semibold text-slate-900">Agreement received</h1><p className="text-xs text-slate-500">{job.filename} · {job.total_pages} pages</p></div></div>

      {error && <div role="alert" className="mt-5 rounded-lg bg-rose-50 border border-rose-200 p-3 text-sm text-rose-800"><p>{error}</p>{job.status === "failed" && <button disabled={retrying} className="mt-3 rounded-md border border-rose-300 px-3 py-1.5 text-xs font-semibold disabled:opacity-50" onClick={() => void handleRetry()}>{retrying ? "Retrying analysis…" : "Retry analysis"}</button>}<button className="ml-3 mt-2 underline" onClick={() => { setJob(null); setError(null); }}>Upload another agreement</button></div>}

      {job.status !== "failed" && !error && <div className="mt-6">
        <div className="flex items-start gap-3"><div className="mt-0.5 h-4 w-4 rounded-full border-2 border-slate-300 border-t-slate-900 animate-spin"/><div className="min-w-0 flex-1"><div className="flex items-center justify-between gap-3"><p className="text-sm font-medium text-slate-900">Preparing your simple loan summary</p><span className="text-sm font-semibold tabular-nums text-teal-300">{progressPercent}%</span></div><p className="text-xs text-slate-500 mt-1">{job.stage}</p></div></div>
        <div className="mt-4 h-2 overflow-hidden rounded-full bg-slate-700" role="progressbar" aria-label="Analysis progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progressPercent}><div className="h-full rounded-full bg-teal-400 transition-[width] duration-500 ease-out" style={{ width: `${progressPercent}%` }} /></div>
      </div>}
    </section></main>;
  }

  return <UploadPage onAnalyze={handleAnalyze} isLoading={isLoading} error={error} />;
}

export default App;
