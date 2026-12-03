import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  FileText,
  Info,
  Search,
  ExternalLink,
  Scale,
  BarChart3,
  ListFilter,
  ShieldAlert,
  Eye,
} from "lucide-react";
import type { AnalysisResponse, FinancialCondition } from "../types/analysis";
import { FinancialCharts } from "./FinancialCharts";
import { PdfSourceViewer } from "./PdfSourceViewer";

type DashboardTab = "summary" | "conditions" | "important" | "contradictions" | "document";

interface AnalysisDashboardProps {
  data: AnalysisResponse;
  onReset: () => void;
}

const IMPORTANT_CATEGORIES = new Set([
  "ADDITIONAL_FEE",
  "LATE_PAYMENT_PENALTY",
  "FORECLOSURE_PREPAYMENT_CHARGE",
  "VARIABLE_INTEREST_RATE",
  "REPAYMENT_CONDITION",
]);

export const AnalysisDashboard: React.FC<AnalysisDashboardProps> = ({ data, onReset }) => {
  const [activeTab, setActiveTab] = useState<DashboardTab>("summary");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [onlyNeedsReview, setOnlyNeedsReview] = useState<boolean>(false);

  const [viewerPage, setViewerPage] = useState<number>(1);
  const [selectedClause, setSelectedClause] = useState<FinancialCondition | null>(
    data.conditions[0] || null
  );
  const [detailPage, setDetailPage] = useState(1);
  const pageSize = 10;
  const findings = data.presentation?.prioritized_findings || data.important_conditions.slice(0, 8);
  const contradictionPairs = data.presentation?.potential_contradictions || data.inconsistencies;

  const categories = useMemo(() => {
    const map = new Map<string, string>();
    for (const c of data.conditions) {
      map.set(c.category, c.friendly_category);
    }
    return Array.from(map.entries());
  }, [data.conditions]);

  const filteredConditions = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return data.conditions.filter((c) => {
      if (selectedCategory !== "ALL" && c.category !== selectedCategory) return false;
      if (onlyNeedsReview && c.validation_status !== "Needs Review") return false;
      if (!q) return true;
      return (
        c.original_text.toLowerCase().includes(q) ||
        c.explanation.toLowerCase().includes(q) ||
        c.friendly_category.toLowerCase().includes(q) ||
        c.amounts_summary.toLowerCase().includes(q)
      );
    });
  }, [data.conditions, searchQuery, selectedCategory, onlyNeedsReview]);

  const importantList = useMemo(() => {
    const byId = new Map<string, FinancialCondition>();
    for (const c of data.important_conditions) {
      byId.set(c.clause_id, c);
    }
    for (const c of data.conditions) {
      if (IMPORTANT_CATEGORIES.has(c.category) && !byId.has(c.clause_id)) {
        byId.set(c.clause_id, c);
      }
    }
    return Array.from(byId.values());
  }, [data.important_conditions, data.conditions]);

  const openClauseInPdf = (clause: FinancialCondition, pageOverride?: number) => {
    setSelectedClause(clause);
    setViewerPage(pageOverride || clause.page_number || 1);
    setActiveTab("document");
  };

  const openClauseByIdInPdf = (clauseId: string, pageNumber: number) => {
    const found = data.conditions.find((c) => c.clause_id === clauseId) || null;
    setSelectedClause(found);
    setViewerPage(pageNumber || found?.page_number || 1);
    setActiveTab("document");
  };

  const navItems: Array<{ id: DashboardTab; label: string; count?: number; icon: React.ReactNode }> = [
    { id: "summary", label: "Financial Summary", icon: <BarChart3 className="w-4 h-4" /> },
    {
      id: "conditions",
      label: "Financial Conditions",
      count: undefined,
      icon: <ListFilter className="w-4 h-4" />,
    },
    {
      id: "important",
      label: "Important Conditions",
      count: undefined,
      icon: <ShieldAlert className="w-4 h-4" />,
    },
    {
      id: "contradictions",
      label: "Possible Contradictions",
      count: undefined,
      icon: <Scale className="w-4 h-4" />,
    },
    {
      id: "document",
      label: "View Original Document",
      icon: <Eye className="w-4 h-4" />,
    },
  ];

  return (
    <div className="min-h-screen fintech-dashboard flex flex-col">
      {/* Top Bar */}
      <header className="border-b border-slate-200 bg-white sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-slate-900 text-white flex items-center justify-center font-semibold text-sm shrink-0">
              FC
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="font-semibold text-slate-900 text-base truncate">{data.filename}</h1>
                <span className="hidden sm:inline-block text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                  {data.document_type} · {data.total_pages} page{data.total_pages === 1 ? "" : "s"}
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Analysis mode:{" "}
                <span className="font-medium text-slate-700">
                  {data.analysis_mode === "ml" ? "AI Language & NLI Mode" : "Rule-Based Fallback Mode"}
                </span>
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1.5 text-xs font-medium px-3 py-2 rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100 transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Analyze Another PDF
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="max-w-6xl mx-auto px-4 sm:px-6 flex gap-1 overflow-x-auto border-t border-slate-100">
          {navItems.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 px-3.5 py-3 text-sm font-medium border-b-2 whitespace-nowrap transition-colors ${
                  active
                    ? "border-slate-900 text-slate-900"
                    : "border-transparent text-slate-500 hover:text-slate-800"
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
                {typeof tab.count === "number" && (
                  <span
                    className={`text-xs px-1.5 py-0.5 rounded-full ${
                      active ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </header>

      <main className="max-w-6xl w-full mx-auto px-4 sm:px-6 py-6 space-y-6 flex-1">
        {/* System / Mode / OCR Notices */}
        {data.notices.length > 0 && (
          <div className="bg-amber-50/70 border border-amber-200 rounded-xl px-4 py-3 space-y-1">
            {data.notices.map((notice, idx) => (
              <div key={idx} className="flex items-start gap-2 text-xs text-amber-900">
                <Info className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" />
                <span>{notice}</span>
              </div>
            ))}
          </div>
        )}

        {/* Section 1: Loan Overview */}
        <section aria-label="Loan Overview">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
            Loan Overview
          </h2>
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <OverviewCell
              label="Loan Amount"
              value={data.overview.loan_amount || "Not specified"}
              muted={!data.overview.loan_amount}
            />
            <OverviewCell
              label="Interest Rate"
              value={data.overview.interest_rate || "Not specified"}
              muted={!data.overview.interest_rate}
            />
            <OverviewCell
              label="Loan Duration"
              value={data.overview.loan_tenure || "Not specified"}
              muted={!data.overview.loan_tenure}
            />
            <OverviewCell label="Monthly EMI" value={data.overview.emi || "Not specified"} muted={!data.overview.emi} />
            <OverviewCell label="Processing Fee" value={data.overview.processing_fee || "Not specified"} muted={!data.overview.processing_fee} />
          </div>
        </section>

        {/* Active Tab Content */}
        {activeTab === "summary" && (
          <section className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Agreement at a glance</h2>
                <p className="text-sm text-slate-500">The main loan terms and the items most useful to review first.</p>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-900">What this agreement says</h3>
              <p className="text-sm text-slate-700 mt-2">This {data.document_type.toLowerCase()} is {data.overview.loan_amount ? `for ${data.overview.loan_amount}` : "a loan agreement"}{data.overview.interest_rate ? ` at ${data.overview.interest_rate}` : ""}{data.overview.loan_tenure ? ` over ${data.overview.loan_tenure}` : ""}{data.overview.emi ? `, with an EMI of ${data.overview.emi}` : ""}. Review the findings below for additional charges, repayment rules, or terms that may need clarification.</p>
              <p className="text-xs text-slate-500 mt-2">{data.filename} · {data.total_pages} pages · {data.presentation?.executive_summary.obligation_count ?? data.conditions.length} unique financial conditions found</p>
            </div>

            {/* Concise quick-access list of top important findings */}
            {findings.length > 0 && (
              <div className="bg-white border border-slate-200 rounded-xl p-5">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-slate-900">Key findings</h3>
                  <span className="text-xs text-slate-500">Prioritized · {findings.length}</span>
                </div>
                <div className="divide-y divide-slate-100">
                  {findings.map((item) => (
                    <div key={item.clause_id} className="py-3 flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-xs font-medium text-slate-800">{item.friendly_category}</span>
                          <span className={`text-xs px-2 py-0.5 rounded ${item.attention_flag ? "bg-amber-50 text-amber-800" : "bg-slate-100 text-slate-600"}`}>{item.attention_flag ? "Review" : "Worth noting"}</span>
                          {item.amounts_summary !== "Not specified" && (
                            <span className="text-xs font-medium text-blue-700 bg-blue-50 px-2 py-0.5 rounded">
                              {item.amounts_summary}
                            </span>
                          )}
                          <span className="text-xs text-slate-400">Page{(item.page_numbers || [item.page_number]).length > 1 ? "s" : ""} {(item.page_numbers || [item.page_number]).join(", ")}</span>
                        </div>
                        <p className="text-sm text-slate-700">{item.explanation}</p>
                        <p className="text-xs text-slate-500 mt-1">Why it matters: {item.why_it_matters}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => openClauseInPdf(data.conditions.find(c => c.clause_id === item.clause_id) || item)}
                        className="text-xs font-medium text-slate-700 hover:text-slate-950 inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md border border-slate-200 hover:bg-slate-50 shrink-0"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                        View source
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
            <details className="bg-white border border-slate-200 rounded-xl p-5"><summary className="cursor-pointer text-sm font-semibold text-slate-900">Financial breakdown</summary>
              {(data.presentation?.categories || []).length > 0 && <div className="grid sm:grid-cols-2 gap-2 my-4">{data.presentation!.categories.map(g => <div key={g.category} className="rounded-lg bg-slate-50 p-3 text-sm"><span className="font-medium">{g.label}</span><span className="float-right text-slate-600">{g.unique_count} unique · {g.mention_count} mentions</span></div>)}</div>}
              <FinancialCharts charts={{ ...data.charts, category_distribution: (data.presentation?.categories || []).map(g => ({ category: g.category, label: g.label, count: g.unique_count })) }} onSelectClauseId={openClauseByIdInPdf} />
            </details>
            {contradictionPairs.length > 0 && <div className="bg-white border border-amber-200 rounded-xl p-5"><h3 className="text-sm font-semibold text-slate-900">Terms to clarify</h3><p className="text-xs text-slate-600 mt-1">{contradictionPairs.length} possible clause pair(s) need human review. Automated flags are not legal conclusions.</p><button className="text-sm text-blue-700 mt-3" onClick={() => setActiveTab("contradictions")}>Review possible conflicts</button></div>}
          </section>
        )}

        {activeTab === "conditions" && (
          <section className="space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Financial Conditions</h2>
                <p className="text-sm text-slate-500">
                  Original clauses paired with validated plain-English explanations.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search clauses or amounts..."
                    className="pl-9 pr-3 py-1.5 text-sm border border-slate-200 rounded-lg bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-300"
                  />
                </div>
                <select
                  value={selectedCategory}
                  onChange={(e) => setSelectedCategory(e.target.value)}
                  className="py-1.5 px-3 text-sm border border-slate-200 rounded-lg bg-white text-slate-800"
                >
                  <option value="ALL">All categories</option>
                  {categories.map(([cat, label]) => (
                    <option key={cat} value={cat}>
                      {label}
                    </option>
                  ))}
                </select>
                <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg px-3 py-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={onlyNeedsReview}
                    onChange={(e) => setOnlyNeedsReview(e.target.checked)}
                    className="rounded border-slate-300"
                  />
                  Needs Review only
                </label>
              </div>
            </div>

            {filteredConditions.length === 0 ? (
              <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-500">
                No financial conditions match your current filter.
              </div>
            ) : (
              <div className="space-y-4">
                {filteredConditions.slice((detailPage - 1) * pageSize, detailPage * pageSize).map((clause) => (
                  <ClauseCard key={clause.clause_id} clause={clause} onViewInPdf={openClauseInPdf} />
                ))}
                <div className="flex items-center justify-between text-sm"><span className="text-slate-500">Showing {Math.min(filteredConditions.length, (detailPage - 1) * pageSize + 1)}–{Math.min(filteredConditions.length, detailPage * pageSize)} of {filteredConditions.length}</span><div className="flex gap-2"><button disabled={detailPage <= 1} onClick={() => setDetailPage(p => Math.max(1, p - 1))} className="px-3 py-1 border rounded disabled:opacity-40">Previous</button><button disabled={detailPage * pageSize >= filteredConditions.length} onClick={() => setDetailPage(p => p + 1)} className="px-3 py-1 border rounded disabled:opacity-40">Next</button></div></div>
              </div>
            )}
          </section>
        )}

        {activeTab === "important" && (
          <section className="space-y-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Important Conditions</h2>
              <p className="text-sm text-slate-500">
                Additional fees, late payment penalties, foreclosure/prepayment charges, variable rates, and
                repayment rules highlighted for closer attention.
              </p>
            </div>

            {importantList.length === 0 ? (
              <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-500">
                No special fee, penalty, foreclosure, or variable-rate clauses were detected.
              </div>
            ) : (
              <div className="space-y-4">
                {findings.map((clause) => (
                  <ClauseCard key={clause.clause_id} clause={clause} onViewInPdf={openClauseInPdf} highlightImportant />
                ))}
              </div>
            )}
          </section>
        )}

        {activeTab === "contradictions" && (
          <section className="space-y-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Possible Contradictions</h2>
              <p className="text-sm text-slate-500">
                Pairs of clauses that may conflict or require clarification. Automated checks assist human review
                and do not constitute a legal determination.
              </p>
            </div>

            <div className="bg-slate-100 border border-slate-200 rounded-xl px-4 py-3 flex items-start gap-2.5 text-xs text-slate-700">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>
                <strong>Requires Human Review:</strong> Contradiction flags reflect automated NLP and rule
                comparisons between clauses. Conditional exceptions, borrower categories, or external schedules
                may resolve an apparent conflict.
              </span>
            </div>

            {contradictionPairs.length === 0 ? (
              <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-600">
                No potential contradictions were detected between financial clauses in this document.
                <span className="block text-xs text-slate-400 mt-1">
                  This indicates no conflict was flagged by automated checks, not a legal guarantee of consistency.
                </span>
              </div>
            ) : (
              <div className="space-y-4">
                {contradictionPairs.map((pair, idx) => (
                  <div key={`${pair.clause_a_id}-${pair.clause_b_id}-${idx}`} className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`text-xs font-medium px-2.5 py-0.5 rounded-full ${
                            pair.financial_assessment === "POSSIBLE_CONTRADICTION"
                              ? "bg-rose-50 text-rose-800 border border-rose-200"
                              : "bg-amber-50 text-amber-800 border border-amber-200"
                          }`}
                        >
                          {pair.financial_assessment === "POSSIBLE_CONTRADICTION"
                            ? "Possible Contradiction — Requires Human Review"
                            : "Requires Human Review"}
                        </span>
                        {pair.nli_summary_label && (
                          <span className="text-xs text-slate-500">
                            NLI signal: <span className="font-medium text-slate-700">{pair.nli_summary_label}</span>
                          </span>
                        )}
                      </div>
                    </div>

                    <p className="text-sm text-slate-800">{pair.reason}</p>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <div className="border border-slate-200 rounded-lg p-3.5 bg-slate-50 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-slate-700">
                            Clause A · Page {pair.clause_a_page}
                          </span>
                          <button
                            type="button"
                            onClick={() => openClauseByIdInPdf(pair.clause_a_id, pair.clause_a_page)}
                            className="text-xs font-medium text-blue-700 hover:text-blue-900 inline-flex items-center gap-1"
                          >
                            <FileText className="w-3.5 h-3.5" />
                            View Page {pair.clause_a_page}
                          </button>
                        </div>
                        <p className="text-xs text-slate-700 leading-relaxed">{pair.clause_a_text}</p>
                      </div>

                      <div className="border border-slate-200 rounded-lg p-3.5 bg-slate-50 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-slate-700">
                            Clause B · Page {pair.clause_b_page}
                          </span>
                          <button
                            type="button"
                            onClick={() => openClauseByIdInPdf(pair.clause_b_id, pair.clause_b_page)}
                            className="text-xs font-medium text-blue-700 hover:text-blue-900 inline-flex items-center gap-1"
                          >
                            <FileText className="w-3.5 h-3.5" />
                            View Page {pair.clause_b_page}
                          </button>
                        </div>
                        <p className="text-xs text-slate-700 leading-relaxed">{pair.clause_b_text}</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {activeTab === "document" && (
          <section className="space-y-4">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">View Original Document</h2>
              <p className="text-sm text-slate-500">
                Navigate pages and inspect highlighted source clauses alongside plain-English explanations.
              </p>
            </div>
            <PdfSourceViewer
              documentId={data.document_id}
              totalPages={data.total_pages}
              pages={data.pages}
              conditions={data.conditions}
              activePage={viewerPage}
              selectedClause={selectedClause}
              onPageChange={setViewerPage}
              onSelectClause={setSelectedClause}
            />
          </section>
        )}
      </main>

      <footer className="border-t border-slate-200 bg-white mt-12">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 text-xs text-slate-500 flex flex-wrap items-center justify-between gap-2">
          <span>{data.disclaimer}</span>
          <span>Document ID: {data.document_id}</span>
        </div>
      </footer>
    </div>
  );
};

const OverviewCell: React.FC<{
  label: string;
  value: string;
  subtext?: string;
  muted?: boolean;
}> = ({ label, value, subtext, muted }) => (
  <div className="bg-white border border-slate-200 rounded-xl p-4">
    <p className="text-xs font-medium text-slate-500 mb-1">{label}</p>
    <p className={`text-lg font-semibold truncate ${muted ? "text-slate-400 font-normal text-base" : "text-slate-900"}`}>
      {value}
    </p>
    {subtext && <p className="text-xs text-amber-700 mt-1">{subtext}</p>}
  </div>
);

const ClauseCard: React.FC<{
  clause: FinancialCondition;
  onViewInPdf: (clause: FinancialCondition) => void;
  highlightImportant?: boolean;
}> = ({ clause, onViewInPdf, highlightImportant = false }) => {
  const verified = clause.validation_status === "Verified";

  return (
    <article className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-800">
            {clause.friendly_category}
          </span>
          {clause.amounts_summary !== "Not specified" && (
            <span className="text-xs font-medium px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-800 border border-blue-100">
              {clause.amounts_summary}
            </span>
          )}
          <span className="text-xs text-slate-500">
            Page {clause.page_number}
            {clause.section_heading ? ` · ${clause.section_heading}` : ""}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1 text-xs font-medium px-2.5 py-0.5 rounded-full ${
              verified
                ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                : "bg-amber-50 text-amber-800 border border-amber-200"
            }`}
          >
            {verified ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertTriangle className="w-3.5 h-3.5" />}
            {clause.validation_status}
          </span>

          <button
            type="button"
            onClick={() => onViewInPdf(clause)}
            className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            View in PDF
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Plain-English Explanation
          </h3>
          <p className="text-sm text-slate-900 leading-relaxed bg-blue-50/40 border border-blue-100 rounded-lg p-3">
            {clause.explanation}
          </p>
          {clause.fallback_used && clause.fallback_message && (
            <p className="text-xs text-amber-800">{clause.fallback_message}</p>
          )}
        </div>

        <div className="space-y-1.5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Original Clause
          </h3>
          <p className="text-xs text-slate-700 leading-relaxed bg-slate-50 border border-slate-200 rounded-lg p-3 whitespace-pre-wrap">
            {clause.original_text}
          </p>
        </div>
      </div>

      <div className="text-xs text-slate-600 space-y-1.5 pt-1 border-t border-slate-100">
        <p>
          <span className="font-medium text-slate-800">
            {highlightImportant ? "Why this requires attention: " : "Why this matters: "}
          </span>
          {clause.why_it_matters}
        </p>

        {(clause.applicability_conditions.length > 0 || clause.exceptions.length > 0) && (
          <div className="flex flex-wrap gap-x-6 gap-y-1">
            {clause.applicability_conditions.length > 0 && (
              <p>
                <span className="font-medium text-slate-800">Conditions: </span>
                {clause.applicability_conditions.slice(0, 2).join(" | ")}
              </p>
            )}
            {clause.exceptions.length > 0 && (
              <p>
                <span className="font-medium text-slate-800">Exceptions: </span>
                {clause.exceptions.slice(0, 2).join(" | ")}
              </p>
            )}
          </div>
        )}

        {clause.validation_issues.length > 0 && (
          <p className="text-amber-800">
            <span className="font-medium">Validation note: </span>
            {clause.validation_issues.join(" ")}
          </p>
        )}
      </div>
    </article>
  );
};
