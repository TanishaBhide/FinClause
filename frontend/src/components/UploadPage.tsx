import React, { useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  ChevronDown,
  ChevronUp,
  FileText,
  FileUp,
  ShieldCheck,
  X,
} from "lucide-react";

interface UploadPageProps {
  onAnalyze: (params: { file: File; kfsFile: File | null; useOcr: boolean }) => Promise<void>;
  isLoading: boolean;
  error: string | null;
}

export const UploadPage: React.FC<UploadPageProps> = ({ onAnalyze, isLoading, error }) => {
  const [file, setFile] = useState<File | null>(null);
  const [kfsFile, setKfsFile] = useState<File | null>(null);
  const [useOcr, setUseOcr] = useState(true);
  const [showOptions, setShowOptions] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const kfsInputRef = useRef<HTMLInputElement>(null);

  const validateAndSetFile = (selected?: File) => {
    setLocalError(null);
    if (!selected) return;
    if (!selected.name.toLowerCase().endsWith(".pdf") && selected.type !== "application/pdf") {
      setLocalError("Choose a PDF document to continue.");
      return;
    }
    setFile(selected);
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!file || isLoading) return;
    setLocalError(null);
    await onAnalyze({ file, kfsFile, useOcr });
  };

  const displayError = localError || error;

  return (
    <div className="fintech-upload-page min-h-screen flex flex-col">
      <header className="fintech-topbar">
        <div className="fintech-topbar-inner">
          <a className="fintech-brand" href="#top" aria-label="FinClause home">
            <span className="fintech-brand-mark">FC</span>
            <span className="fintech-brand-copy"><strong>FinClause</strong><small>LOAN CLARITY PLATFORM</small></span>
          </a>
          <nav className="fintech-nav-links" aria-label="Main navigation">
            <a href="#how-it-works">How it works</a>
            <a href="#trust">Source-backed review</a>
          </nav>
          <div className="fintech-secure-label"><span className="secure-dot" /> Private document workspace</div>
        </div>
      </header>

      <main id="top" className="fintech-hero fintech-grid-bg">
        <div className="fintech-hero-content">
          <section className="fintech-hero-copy animate-fade-up">
            <div className="fintech-eyebrow"><span className="eyebrow-rule" /> PERSONAL LOAN REVIEW, MADE CLEAR</div>
            <h1>Understand every clause.<br /><span>Know every cost.</span></h1>
            <p className="fintech-hero-description">
              Turn a lengthy loan agreement into a clear view of your rate, repayments, fees and terms worth reviewing.
            </p>
            <div className="fintech-proof-points" id="how-it-works">
              <div><span className="proof-number">01</span><span><strong>Extract</strong><small>Key terms and figures</small></span></div>
              <div><span className="proof-number">02</span><span><strong>Prioritize</strong><small>What deserves attention</small></span></div>
              <div><span className="proof-number">03</span><span><strong>Verify</strong><small>Every finding has a source</small></span></div>
            </div>
            <div className="fintech-trust-line" id="trust"><ShieldCheck size={17} /><span>Findings stay connected to the original clause and page.</span></div>
          </section>

          <form onSubmit={handleSubmit} className="fintech-upload-card animate-fade-up animate-delay-2">
            <div className="upload-card-heading">
              <div><span className="upload-card-kicker">DOCUMENT WORKSPACE</span><h2>Start your agreement review</h2></div>
              <span className="pdf-pill"><FileText size={14} /> PDF</span>
            </div>

            <input
              ref={fileInputRef}
              id="loan-pdf-input"
              type="file"
              accept=".pdf,application/pdf"
              className="sr-only"
              onChange={(event) => validateAndSetFile(event.target.files?.[0])}
              disabled={isLoading}
            />

            <label
              htmlFor="loan-pdf-input"
              onDragOver={(event) => { event.preventDefault(); if (!isLoading) setIsDragging(true); }}
              onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node)) setIsDragging(false); }}
              onDrop={(event) => { event.preventDefault(); setIsDragging(false); if (!isLoading) validateAndSetFile(event.dataTransfer.files?.[0]); }}
              className={`fintech-dropzone ${isDragging ? "is-dragging" : ""} ${file ? "has-file" : ""} ${isLoading ? "is-disabled" : ""}`}
            >
              <span className="dropzone-icon"><FileUp size={23} strokeWidth={1.7} /></span>
              <span className="dropzone-copy">
                <strong>{isDragging ? "Drop to add your agreement" : file ? "Replace agreement PDF" : "Drop your loan agreement here"}</strong>
                <small>or <span className="browse-link">browse files</span> from your device</small>
              </span>
              <span className="dropzone-arrow"><ArrowUpRight size={17} /></span>
            </label>
            <div className="upload-format-row"><span>PDF documents</span><span className="format-divider" /><span>Up to 25 MB</span><span className="format-divider" /><span>Digital or scanned</span></div>

            {file && <div className="selected-file-card animate-panel-enter">
              <span className="selected-file-icon"><FileText size={18} /></span>
              <span className="selected-file-copy"><strong title={file.name}>{file.name}</strong><small>{(file.size / 1024 / 1024).toFixed(2)} MB <span className="file-status-dot" /> Ready to review</small></span>
              {!isLoading && <button type="button" className="icon-button" aria-label="Remove selected PDF" onClick={() => { setFile(null); if (fileInputRef.current) fileInputRef.current.value = ""; }}><X size={16} /></button>}
            </div>}

            <div className="fintech-options">
              <button type="button" className="options-trigger" aria-expanded={showOptions} onClick={() => setShowOptions((shown) => !shown)}>
                <span>Optional document settings</span>{showOptions ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </button>
              {showOptions && <div className="options-panel animate-panel-enter">
                <label className="toggle-row"><input type="checkbox" checked={useOcr} onChange={(event) => setUseOcr(event.target.checked)} disabled={isLoading} /><span><strong>Read scanned pages with OCR</strong><small>Scanned pages are detected and read automatically.</small></span></label>
                <div className="kfs-picker"><label htmlFor="kfs-pdf-input">Key Fact Statement <span>Optional</span></label><input ref={kfsInputRef} id="kfs-pdf-input" type="file" accept=".pdf,application/pdf" onChange={(event) => setKfsFile(event.target.files?.[0] || null)} disabled={isLoading} />{kfsFile && <button type="button" className="clear-kfs" onClick={() => { setKfsFile(null); if (kfsInputRef.current) kfsInputRef.current.value = ""; }}>Remove {kfsFile.name}</button>}</div>
              </div>}
            </div>

            {displayError && <div role="alert" className="fintech-error"><AlertCircle size={17} /><span>{displayError}</span></div>}

            <button type="submit" disabled={!file || isLoading} className="fintech-primary-button">
              {isLoading ? <><span className="button-loader" /><span>Sending agreement…</span></> : <><span>Analyze agreement</span><ArrowRight size={18} /></>}
            </button>

            <div className="upload-card-foot"><BadgeCheck size={16} /><span>Source-linked findings. Your original PDF remains the evidence.</span></div>
          </form>
        </div>

        <div className="fintech-hero-foot"><span>FINANCIAL CLARITY, DOWN TO THE SOURCE</span><span>Built for careful agreement review</span></div>
      </main>
    </div>
  );
};
