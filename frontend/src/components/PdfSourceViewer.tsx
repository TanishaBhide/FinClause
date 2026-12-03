import React, { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, CheckCircle2, AlertTriangle, FileSearch } from "lucide-react";
import { getPageImageUrl } from "../api/client";
import type { FinancialCondition, PageMeta } from "../types/analysis";

interface PdfSourceViewerProps {
  documentId: string;
  totalPages: number;
  pages: PageMeta[];
  conditions: FinancialCondition[];
  activePage: number;
  selectedClause: FinancialCondition | null;
  onPageChange: (page: number) => void;
  onSelectClause: (clause: FinancialCondition | null) => void;
}

export const PdfSourceViewer: React.FC<PdfSourceViewerProps> = ({
  documentId,
  totalPages,
  pages,
  conditions,
  activePage,
  selectedClause,
  onPageChange,
  onSelectClause,
}) => {
  const [zoom, setZoom] = useState<number>(1.6);
  const [imgLoading, setImgLoading] = useState<boolean>(true);
  const [imgError, setImgError] = useState<boolean>(false);

  const pageMeta = useMemo(
    () => pages.find((p) => p.page_number === activePage) || { page_number: activePage, width: 595, height: 842 },
    [pages, activePage]
  );

  const pageConditions = useMemo(
    () => conditions.filter((c) => c.page_numbers.includes(activePage) || c.page_number === activePage),
    [conditions, activePage]
  );

  const clauseBoxes = useMemo(() => {
    if (!selectedClause) return [];
    return selectedClause.source_locations
      .filter((loc) => loc.page_number === activePage && loc.bbox)
      .map((loc) => loc.bbox!);
  }, [selectedClause, activePage]);

  const entityBoxes = useMemo(() => {
    if (!selectedClause) return [];
    return selectedClause.entity_bboxes
      .filter((group) => group.page_number === activePage)
      .flatMap((group) => group.bboxes);
  }, [selectedClause, activePage]);

  const hasStructuredHighlights = clauseBoxes.length > 0 || entityBoxes.length > 0;
  const pageUrl = getPageImageUrl(documentId, activePage, {
    zoom,
    clauseId: !hasStructuredHighlights && selectedClause ? selectedClause.clause_id : null,
    highlight: !hasStructuredHighlights && Boolean(selectedClause),
  });

  useEffect(() => {
    setImgLoading(true);
    setImgError(false);
  }, [pageUrl]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left: Rendered PDF Page with Member 1 Bounding Box Overlay */}
      <div className="lg:col-span-7 bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onPageChange(Math.max(1, activePage - 1))}
              disabled={activePage <= 1}
              className="p-1.5 rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-100 disabled:opacity-40"
              aria-label="Previous page"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <div className="flex items-center gap-1.5 text-sm text-slate-700">
              <span>Page</span>
              <select
                value={activePage}
                onChange={(e) => onPageChange(Number(e.target.value))}
                className="rounded-md border border-slate-200 bg-white px-2 py-1 text-sm font-medium text-slate-900"
              >
                {Array.from({ length: totalPages }, (_, idx) => idx + 1).map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
              <span className="text-slate-500">of {totalPages}</span>
            </div>
            <button
              type="button"
              onClick={() => onPageChange(Math.min(totalPages, activePage + 1))}
              disabled={activePage >= totalPages}
              className="p-1.5 rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-100 disabled:opacity-40"
              aria-label="Next page"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(1.0, Number((z - 0.2).toFixed(1))))}
              className="p-1.5 rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
              aria-label="Zoom out"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <span className="text-xs font-medium text-slate-600 w-12 text-center">
              {Math.round((zoom / 1.6) * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(2.6, Number((z + 0.2).toFixed(1))))}
              className="p-1.5 rounded-md border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
              aria-label="Zoom in"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="p-4 bg-slate-100 overflow-auto max-h-[760px] flex justify-center">
          <div className="relative inline-block shadow-sm bg-white border border-slate-200">
            <img
              src={pageUrl}
              alt={`Document page ${activePage}`}
              onLoad={() => {
                setImgLoading(false);
                setImgError(false);
              }}
              onError={() => {
                setImgLoading(false);
                setImgError(true);
              }}
              className="block max-w-full h-auto"
            />
            {pageMeta.width > 0 && pageMeta.height > 0 && hasStructuredHighlights && (
              <svg
                viewBox={`0 0 ${pageMeta.width} ${pageMeta.height}`}
                className="absolute inset-0 w-full h-full pointer-events-none"
                preserveAspectRatio="none"
              >
                {clauseBoxes.map((b, idx) => (
                  <rect
                    key={`cl-${idx}`}
                    x={Math.max(0, b.x0 - 2)}
                    y={Math.max(0, b.y0 - 2)}
                    width={Math.max(2, b.x1 - b.x0 + 4)}
                    height={Math.max(2, b.y1 - b.y0 + 4)}
                    rx={2}
                    fill="rgba(37, 99, 235, 0.14)"
                    stroke="rgba(30, 64, 175, 0.85)"
                    strokeWidth={1.4}
                  />
                ))}
                {entityBoxes.map((b, idx) => (
                  <rect
                    key={`ent-${idx}`}
                    x={Math.max(0, b.x0 - 1.5)}
                    y={Math.max(0, b.y0 - 1.5)}
                    width={Math.max(2, b.x1 - b.x0 + 3)}
                    height={Math.max(2, b.y1 - b.y0 + 3)}
                    rx={2}
                    fill="rgba(245, 158, 11, 0.24)"
                    stroke="rgba(180, 83, 9, 0.92)"
                    strokeWidth={1.4}
                  />
                ))}
              </svg>
            )}
            {imgLoading && !imgError && (
              <div className="absolute inset-0 bg-white/40 flex items-center justify-center text-xs text-slate-600">
                Rendering page...
              </div>
            )}
            {imgError && (
              <div className="p-8 text-center text-xs text-rose-700 bg-rose-50">
                Could not render this page image. Please ensure the backend session is active or re-upload the PDF.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Right: Selected Clause Original vs Simplified + Page Clauses */}
      <div className="lg:col-span-5 space-y-4">
        {selectedClause ? (
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="inline-block text-xs font-medium px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700">
                  {selectedClause.friendly_category}
                </span>
                <p className="text-xs text-slate-500 mt-1.5">
                  Source Page {selectedClause.page_number}
                  {selectedClause.section_heading ? ` · ${selectedClause.section_heading}` : ""}
                </p>
              </div>
              <span
                className={`inline-flex items-center gap-1 text-xs font-medium px-2.5 py-0.5 rounded-full ${
                  selectedClause.validation_status === "Verified"
                    ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                    : "bg-amber-50 text-amber-800 border border-amber-200"
                }`}
              >
                {selectedClause.validation_status === "Verified" ? (
                  <CheckCircle2 className="w-3.5 h-3.5" />
                ) : (
                  <AlertTriangle className="w-3.5 h-3.5" />
                )}
                {selectedClause.validation_status}
              </span>
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Plain-English Explanation
              </h4>
              <p className="text-sm text-slate-900 leading-relaxed bg-blue-50/50 border border-blue-100 rounded-lg p-3">
                {selectedClause.explanation}
              </p>
              {selectedClause.fallback_used && selectedClause.fallback_message && (
                <p className="text-xs text-amber-800 mt-1.5">{selectedClause.fallback_message}</p>
              )}
            </div>

            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                Original Clause Text
              </h4>
              <p className="text-xs text-slate-700 leading-relaxed bg-slate-50 border border-slate-200 rounded-lg p-3 whitespace-pre-wrap">
                {selectedClause.original_text}
              </p>
            </div>

            {selectedClause.amounts_summary !== "Not specified" && (
              <div className="text-xs text-slate-600">
                <span className="font-medium text-slate-800">Extracted figures:</span>{" "}
                {selectedClause.amounts_summary}
              </div>
            )}

            {!hasStructuredHighlights && (
              <p className="text-xs text-slate-500">
                {selectedClause.page_numbers.includes(activePage)
                  ? "Exact word bounding boxes were not recorded for this clause; showing page location."
                  : `Selected clause is on page ${selectedClause.page_number}.`}
              </p>
            )}
          </div>
        ) : (
          <div className="bg-white border border-slate-200 rounded-xl p-5 text-sm text-slate-600 flex items-start gap-3">
            <FileSearch className="w-5 h-5 text-slate-400 shrink-0 mt-0.5" />
            <p>
              Select any financial condition below or from the Financial Conditions tab to highlight its exact
              location on the document page.
            </p>
          </div>
        )}

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h4 className="text-sm font-semibold text-slate-900 mb-3">
            Financial Clauses on Page {activePage} ({pageConditions.length})
          </h4>
          {pageConditions.length === 0 ? (
            <p className="text-xs text-slate-500">No financial clauses detected on this page.</p>
          ) : (
            <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
              {pageConditions.map((c) => {
                const isSelected = selectedClause?.clause_id === c.clause_id;
                return (
                  <button
                    key={c.clause_id}
                    type="button"
                    onClick={() => onSelectClause(c)}
                    className={`w-full text-left p-3 rounded-lg border transition-colors ${
                      isSelected
                        ? "border-blue-600 bg-blue-50/40"
                        : "border-slate-200 hover:border-slate-300 bg-white"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="text-xs font-medium text-slate-800">{c.friendly_category}</span>
                      {c.amounts_summary !== "Not specified" && (
                        <span className="text-xs font-medium text-blue-700">{c.amounts_summary}</span>
                      )}
                    </div>
                    <p className="text-xs text-slate-600 line-clamp-2">{c.explanation}</p>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
