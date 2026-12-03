import React, { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, FileSearch } from "lucide-react";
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
  onSelectClause: (clause: FinancialCondition) => void;
}

export const PdfSourceViewer: React.FC<PdfSourceViewerProps> = ({
  documentId, totalPages, pages, conditions, activePage, selectedClause, onPageChange, onSelectClause,
}) => {
  const [zoom, setZoom] = useState(1.3);
  const [imgLoading, setImgLoading] = useState(true);
  const [imgError, setImgError] = useState(false);
  const pageMeta = useMemo(() => pages.find(p => p.page_number === activePage) || { page_number: activePage, width: 595, height: 842 }, [pages, activePage]);
  const pageConditions = useMemo(() => conditions.filter(c => c.page_numbers.includes(activePage) || c.page_number === activePage), [conditions, activePage]);
  const highlightTone = (clause: FinancialCondition): "red" | "amber" | "teal" => {
    const text = `${clause.original_text} ${clause.explanation} ${clause.flag_reason || ""}`;
    if (["LATE_PAYMENT_PENALTY", "DEFAULT_CONDITION"].includes(clause.category) || /event of default|consequences of default|accelerat(?:e|ion)|immediately due and payable|dishonou?r|mandate failure|penal charge|late payment/i.test(text)) return "red";
    if (["FORECLOSURE_PREPAYMENT_CHARGE", "ADDITIONAL_FEE", "PROCESSING_FEE", "OTHER_FINANCIAL_OBLIGATION"].includes(clause.category) || clause.attention_flag) return "amber";
    return "teal";
  };
  const shouldHighlight = (clause: FinancialCondition) => {
    const hasActualBox = clause.source_locations.some(loc => loc.page_number === activePage && loc.bbox);
    const isKeyTerm = clause.category === "INTEREST_RATE" || clause.category === "REPAYMENT_CONDITION" || /sanctioned amount|loan amount|principal|\bEMI\b/i.test(clause.original_text);
    return hasActualBox && (clause.clause_id===selectedClause?.clause_id || isKeyTerm || clause.attention_flag || ["LATE_PAYMENT_PENALTY", "FORECLOSURE_PREPAYMENT_CHARGE", "ADDITIONAL_FEE", "PROCESSING_FEE", "OTHER_FINANCIAL_OBLIGATION"].includes(clause.category));
  };
  const highlightedClauses = pageConditions.filter(shouldHighlight);
  const selectedBoxes = useMemo(() => selectedClause?.source_locations.filter(loc => loc.page_number === activePage && loc.bbox).map(loc => loc.bbox!) || [], [selectedClause, activePage]);
  const pageHasBoxes = highlightedClauses.length > 0;
  const selectedHasBoxes = selectedBoxes.length > 0;
  const pageUrl = getPageImageUrl(documentId, activePage, {
    zoom,
    clauseId: selectedClause && selectedClause.page_numbers.includes(activePage) && !selectedHasBoxes ? selectedClause.clause_id : null,
    highlight: Boolean(selectedClause && selectedClause.page_numbers.includes(activePage) && !selectedHasBoxes),
  });
  useEffect(() => { setImgLoading(true); setImgError(false); }, [pageUrl]);

  const selectOnPage = (clause: FinancialCondition) => { onSelectClause(clause); if (clause.page_number !== activePage) onPageChange(clause.page_number); };

  return <section aria-label="Original loan document" className="flex min-h-[650px] flex-col overflow-hidden rounded-2xl border border-slate-700 bg-[#0c1b25] shadow-xl shadow-black/20 xl:h-full xl:min-h-0">
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-700 bg-[#10212c] px-4 py-3">
      <div className="flex items-center gap-2"><FileSearch size={16} className="text-teal-300"/><h2 className="text-sm font-semibold text-slate-100">Original agreement</h2></div>
      <div className="flex items-center gap-2">
        <button type="button" onClick={() => onPageChange(Math.max(1, activePage - 1))} disabled={activePage <= 1} aria-label="Previous page" className="rounded-lg border border-slate-600 p-2 text-slate-200 hover:bg-slate-800 disabled:opacity-40"><ChevronLeft size={16}/></button>
        <span className="text-xs text-slate-400">Page</span>
        <select aria-label="Document page" value={activePage} onChange={e => onPageChange(Number(e.target.value))} className="rounded-lg border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-white">{Array.from({length: totalPages}, (_,i)=><option key={i+1} value={i+1}>{i+1}</option>)}</select>
        <span className="text-xs text-slate-400">of {totalPages}</span>
        <button type="button" onClick={() => onPageChange(Math.min(totalPages, activePage + 1))} disabled={activePage >= totalPages} aria-label="Next page" className="rounded-lg border border-slate-600 p-2 text-slate-200 hover:bg-slate-800 disabled:opacity-40"><ChevronRight size={16}/></button>
      </div>
      <div className="flex items-center gap-2"><button type="button" onClick={() => setZoom(z => Math.max(.8, Number((z-.15).toFixed(2))))} aria-label="Zoom out" className="rounded-lg border border-slate-600 p-2 text-slate-200 hover:bg-slate-800"><ZoomOut size={15}/></button><span className="w-10 text-center text-xs text-slate-400">{Math.round(zoom / 1.3 * 100)}%</span><button type="button" onClick={() => setZoom(z => Math.min(2.5, Number((z+.15).toFixed(2))))} aria-label="Zoom in" className="rounded-lg border border-slate-600 p-2 text-slate-200 hover:bg-slate-800"><ZoomIn size={15}/></button></div>
    </header>
    <div aria-label="Highlight legend" className="flex flex-wrap gap-x-4 gap-y-1 border-b border-slate-800 bg-[#0b1923] px-4 py-2 text-[10px] text-slate-300">
      <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm border border-red-300 bg-red-500/70"/>Risks and penalties</span>
      <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm border border-amber-200 bg-amber-400/70"/>Fees and conditions</span>
      <span className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-sm border border-teal-200 bg-teal-400/70"/>Loan terms and repayments</span>
    </div>
    <div className="flex min-h-0 flex-1 justify-center overflow-auto bg-slate-950 p-4 sm:p-6">
      <div className="relative my-auto inline-block h-fit max-w-full border border-slate-700 bg-white shadow-2xl">
        <img src={pageUrl} alt={`Original loan agreement page ${activePage}`} onLoad={() => {setImgLoading(false);setImgError(false);}} onError={() => {setImgLoading(false);setImgError(true);}} className="block max-w-full h-auto"/>
        {pageHasBoxes && <svg viewBox={`0 0 ${pageMeta.width} ${pageMeta.height}`} className="absolute inset-0 h-full w-full" preserveAspectRatio="none" aria-label="Financial term highlights">
          {highlightedClauses.flatMap(clause => clause.source_locations.filter(loc=>loc.page_number===activePage && loc.bbox).map((loc,index)=>{
            const b=loc.bbox!; const active=selectedClause?.clause_id===clause.clause_id; const tone=highlightTone(clause);
            const fills={red:active?"rgba(239,68,68,.40)":"rgba(239,68,68,.30)",amber:active?"rgba(245,158,11,.40)":"rgba(245,158,11,.30)",teal:active?"rgba(20,184,166,.38)":"rgba(20,184,166,.27)"};
            const strokes={red:"#dc2626",amber:"#d97706",teal:"#0f766e"};
            return <rect key={`${clause.clause_id}-${index}`} x={Math.max(0,b.x0-2)} y={Math.max(0,b.y0-2)} width={Math.max(2,b.x1-b.x0+4)} height={Math.max(2,b.y1-b.y0+4)} rx={2} fill={fills[tone]} stroke={strokes[tone]} strokeWidth={active?2.5:2} vectorEffect="non-scaling-stroke" pointerEvents="all" className="cursor-pointer" role="button" tabIndex={0} aria-label={`Select ${clause.friendly_category}, page ${clause.page_number}`} onClick={()=>selectOnPage(clause)} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();selectOnPage(clause);}}}><title>{clause.friendly_category} · Page {clause.page_number} · {tone} highlight</title></rect>;
          }))}
        </svg>}
        {imgLoading && <div className="absolute inset-0 flex items-center justify-center bg-white/75 text-xs text-slate-700">Rendering page {activePage}…</div>}
        {imgError && <div className="p-8 text-center text-sm text-rose-800 bg-rose-50">Could not render this page. Check that the analysis server is active.</div>}
      </div>
    </div>
    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-700 px-4 py-3 text-xs text-slate-400"><span>{selectedClause ? <>Selected source · Page {selectedClause.page_number}{selectedClause.section_heading ? ` · ${selectedClause.section_heading}` : ""}{!selectedHasBoxes && " · Exact bounding box unavailable; backend page highlight used when possible."}</> : "Summary page references navigate to the corresponding source clause."}</span>{pageConditions.length > 0 && <select aria-label="Financial clauses on this page" value={selectedClause && pageConditions.some(c=>c.clause_id===selectedClause.clause_id) ? selectedClause.clause_id : ""} onChange={e=>{const clause=pageConditions.find(c=>c.clause_id===e.target.value);if(clause)selectOnPage(clause);}} className="max-w-[55%] rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-[11px] text-slate-300"><option value="">Select a highlighted term on page {activePage}</option>{highlightedClauses.map(c=><option key={c.clause_id} value={c.clause_id}>{c.friendly_category} · p.{c.page_number}</option>)}</select>}</div>
  </section>;
};
