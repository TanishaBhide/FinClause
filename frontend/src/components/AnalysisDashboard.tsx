import React, { Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, BarChart3, FileText, Pause, Play, Square, VolumeX } from "lucide-react";
import type { AnalysisResponse, FinancialCondition, PossibleContradiction } from "../types/analysis";
import { PdfSourceViewer } from "./PdfSourceViewer";
const FinancialCharts = lazy(() => import("./FinancialCharts").then(module => ({ default: module.FinancialCharts })));

interface AnalysisDashboardProps { data: AnalysisResponse; onReset: () => void; }
type NarrationState = "idle" | "playing" | "paused";
interface SummaryItem { id: string; text: string; sources: Array<{ id: string; page: number }>; review?: boolean; evidence?: string[]; }
interface SummarySection { id: string; title: string; intro?: string; items: SummaryItem[]; }

const conditionText = (c: FinancialCondition) => `${c.explanation} ${c.original_text} ${c.cleaned_text}`;
const borrowerSummary = (condition: FinancialCondition) => {
  const original = condition.original_text.replace(/\s+/g, " ").trim();
  if (condition.validation_status !== "Verified") return condition.explanation.trim();

  if (/NACH Mandate Failure Charge/i.test(original)) {
    const amount = original.match(/NACH Mandate Failure Charge\s+of\s+([\d,]+(?:\.\d+)?)/i)?.[1];
    const currency = /\u20b9|\bINR\b|\bRs\.?/i.test(original) ? "\u20b9" : "";
    if (amount) return `If an automatic EMI payment fails, you must pay ${currency}${amount} plus GST for each failed attempt.`;
  }
  if (/Right to Prepay/i.test(original)) {
    const emis = original.match(/after payment of\s+(?:six\s*\()?([\d]+)\)?\s+EMIs?/i)?.[1];
    const notice = original.match(/(?:not less than|at least)\s+(?:thirty\s*\()?([\d]+)\)?\s+days/i)?.[1];
    if (emis && notice) return `You can repay part or all of the loan early after ${emis} EMIs. Give at least ${notice} days’ written notice, and make the payment on an EMI due date.`;
  }
  if (/Part-Prepayment/i.test(original)) {
    const minimum = original.match(/minimum amount of\s+([\d,]+)/i)?.[1];
    const rate = original.match(/part-prepayment charge of\s+([\d.]+%)\s+of the amount prepaid/i)?.[1];
    const currency = /\u20b9|\bINR\b|\bRs\.?/i.test(original) ? "\u20b9" : "";
    if (minimum && rate) return `Part-payments must be at least ${currency}${minimum}, in multiples of that amount. A fee of ${rate} of the amount repaid, plus GST, applies. The lender decides whether this reduces your EMI or loan term.`;
  }
  if (/Foreclosure Charges/i.test(original)) {
    const rate = original.match(/foreclosure charge of\s+([\d.]+%)\s+of the principal outstanding\s*,?\s*plus GST/i)?.[1];
    if (rate) return `If you close the loan early, you must pay ${rate} of the remaining principal, plus GST.`;
  }
  if (/processing fee/i.test(original)) {
    const processing = original.match(/processing fee of\s+([\d.]+%)\s+of the sanctioned amount\s*\(\s*([\d,]+)\s*\)\s*,?\s*plus GST/i);
    if (processing) {
      const currency = /\u20b9|\bINR\b|\bRs\.?/i.test(original) ? "\u20b9" : "";
      return `The processing fee is ${processing[1]} of the loan amount (${currency}${processing[2]}), plus GST. It is not refundable.`;
    }
    const admin = original.match(/administrative handling fee of\s+([\d.]+%)\s+of the sanctioned amount\s*\(\s*([\d,]+)\s*\)/i);
    if (admin) {
      const currency = /\u20b9|\bINR\b|\bRs\.?/i.test(original) ? "\u20b9" : "";
      return `An additional administration fee of ${admin[1]} (${currency}${admin[2]}) plus GST is due at disbursement.`;
    }
  }
  if (/rate of interest/i.test(original) && /reducing balance/i.test(original)) {
    return "Interest is recalculated monthly on the remaining loan balance, so the interest portion falls as you repay the principal.";
  }
  if (/Consequences\./i.test(original) && /additional\s+interest at\s+[\d.]+%/i.test(original)) {
    const rate = original.match(/additional\s+interest at\s+([\d.]+)%\s+per annum/i)?.[1];
    if (rate) return `After a default, the lender may demand the full outstanding loan. An extra ${rate}% per year is added to the applicable interest rate, on top of other late charges.`;
  }
  return condition.explanation.trim();
};
const prepareSpeechText = (text: string) => text
  .replace(/\u20b9\s*([\d,]+(?:\.\d+)?)/g, "$1 rupees")
  .replace(/\bINR\b/gi, "rupees")
  .replace(/(\d+(?:\.\d+)?)\s*%/g, "$1 percent");
const firstSentenceChunks = (text: string) => {
  const sentences = text.match(/[^.!?]+[.!?]+|[^.!?]+$/g)?.map(s => s.trim()).filter(Boolean) || [text];
  return sentences.flatMap(sentence => {
    if (sentence.length <= 220) return [sentence];
    const words = sentence.split(/\s+/); const chunks: string[] = []; let current = "";
    for (const word of words) { if (current && `${current} ${word}`.length > 220) { chunks.push(current); current = word; } else current = current ? `${current} ${word}` : word; }
    if (current) chunks.push(current); return chunks;
  });
};

export const AnalysisDashboard: React.FC<AnalysisDashboardProps> = ({ data, onReset }) => {
  const [activeTab, setActiveTab] = useState<"summary" | "graphs">("summary");
  const ranked = useMemo(() => {
    const seen = new Set<string>();
    return [...(data.presentation?.prioritized_findings || []), ...data.important_conditions, ...data.conditions].filter(c => {
      if (seen.has(c.clause_id)) return false; seen.add(c.clause_id); return true;
    });
  }, [data]);
  const find = (predicate: (c: FinancialCondition) => boolean) => ranked.find(predicate);
  const source = (c?: FinancialCondition): SummaryItem["sources"] => c ? [{id:c.clause_id,page:c.page_number}] : [];
  const principalClause = find(c => c.validation_status === "Verified" && /sanctioned amount\s*(?:\(principal\))?/i.test(c.original_text) && /\d[\d,]*/.test(c.original_text));
  const totalInterestClause = find(c => /total interest payable/i.test(c.original_text));
  const totalInterestAmount = totalInterestClause?.original_text.match(/total interest payable(?: over tenure)?[^\d]*([\d,]+(?:\.\d+)?)/i)?.[1];
  const principalMatch = principalClause?.original_text.match(/sanctioned amount\s*(?:\(principal\))?\s*[:\-]?\s*(?:\u20b9|Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i);
  const principalCurrency = principalClause?.original_text.match(/(\u20b9|Rs\.?)/i)?.[1];
  const percentageFrom = (value: string | null) => value?.match(/([\d.]+)\s*%/)?.[1];
  const numberFrom = (value: string | null) => value?.match(/[\d,]+(?:\.\d+)?/)?.[0].replace(/,/g, "");
  const overviewRate = percentageFrom(data.overview.interest_rate);
  const rateClause = ranked.find(c => c.category === "INTEREST_RATE" && /rate of interest|interest rate/i.test(c.original_text) && !!overviewRate && new RegExp(`\\b${overviewRate.replace(".", "\\.")}\\s*%`).test(c.original_text))
    || find(c => c.category === "INTEREST_RATE" && /rate of interest|interest rate/i.test(c.original_text));
  const tenureValue = numberFrom(data.overview.loan_tenure);
  const tenureClause = ranked.find(c => /\btenure\b|repayment period/i.test(c.original_text) && !!tenureValue && c.original_text.replace(/,/g, "").includes(tenureValue))
    || find(c => /\btenure\b|repayment period/i.test(c.original_text) && /\d/.test(c.original_text));
  const emiValue = numberFrom(data.overview.emi);
  const emiClause = ranked.find(c => /equated monthly instalment|monthly instalment|\bemi\b/i.test(c.original_text) && !!emiValue && c.original_text.replace(/,/g, "").includes(emiValue))
    || find(c => /equated monthly instalment|monthly instalment|\bemi\b/i.test(c.original_text) && /\d/.test(c.original_text));
  const overviewProcessingRate = percentageFrom(data.overview.processing_fee);
  const processing = ranked.find(c => /processing fee/i.test(c.original_text) && !!overviewProcessingRate && new RegExp(`\\b${overviewProcessingRate.replace(".", "\\.")}\\s*%`).test(c.original_text))
    || ranked.find(c => c.category === "PROCESSING_FEE");

  const itemFrom = (c: FinancialCondition, review = c.validation_status !== "Verified"): SummaryItem => ({
    id:c.clause_id, text:borrowerSummary(c), sources:source(c), review,
  });
  const take = (predicate:(c:FinancialCondition)=>boolean, count:number, used:Set<string>) => {
    const picked: FinancialCondition[]=[];
    for(const c of ranked) if(!used.has(c.clause_id)&&predicate(c)){used.add(c.clause_id);picked.push(c);if(picked.length===count)break;}
    return picked;
  };

  const sections = useMemo<SummarySection[]>(() => {
    const used=new Set<string>();
    const loanItems:SummaryItem[]=[];
    if(data.overview.loan_amount){const c=principalClause||find(x=>/sanctioned amount|loan amount|principal/i.test(x.original_text));if(c)used.add(c.clause_id);loanItems.push({id:"loan-amount",text:`The loan amount is ${data.overview.loan_amount}.`,sources:source(c)});}
    else if(principalClause){used.add(principalClause.clause_id);loanItems.push({id:`principal-${principalClause.clause_id}`,text:principalMatch?`The agreement lists a loan principal of ${principalCurrency||""}${principalMatch[1]}.`:principalClause.explanation.trim(),sources:source(principalClause)});}
    else loanItems.push({id:"loan-amount-missing",text:"The loan amount was not available in the extracted agreement details.",sources:[]});
    if(data.overview.interest_rate){if(rateClause)used.add(rateClause.clause_id);loanItems.push({id:"interest-rate",text:`The interest rate is ${data.overview.interest_rate}.`,sources:source(rateClause)});}
    else loanItems.push({id:"interest-rate-missing",text:"An applicable interest rate was not available in the extracted agreement details.",sources:[]});
    if(totalInterestClause&&totalInterestAmount){used.add(totalInterestClause.clause_id);const currency=/\u20b9|\bINR\b|\bRs\.?/i.test(totalInterestClause.original_text)?"\u20b9":"";loanItems.push({id:"total-interest",text:`The document estimates total interest over the loan term at ${currency}${totalInterestAmount}.`,sources:source(totalInterestClause),review:totalInterestClause.validation_status!=="Verified"});}
    if(rateClause){const terms=rateClause.explanation.trim();if(terms && !terms.toLowerCase().includes((data.overview.interest_rate||"~~none~~").toLowerCase()))loanItems.push(itemFrom(rateClause));}
    const disbursement=take(c=>/disburs|payout|disbursement/i.test(conditionText(c)),1,used);
    loanItems.push(...disbursement.map(c=>itemFrom(c)));

    const repayment=take(c=>c.category==="REPAYMENT_CONDITION" && /due date|instalment|installment|repayment|mandate|emi/i.test(conditionText(c)),1,used);
    const fee=take(c=>c.category==="ADDITIONAL_FEE"||c.category==="PROCESSING_FEE",2,used);
    const defaultItems=take(c=>/(?:consequences|remedies).*default|on occurrence of an event of default|upon .*event of default/i.test(c.original_text),2,used);
    const late=take(c=>c.category==="LATE_PAYMENT_PENALTY" && /(penal charge|overdue amount|dishonour charge|late payment|mandate failure|failed presentation)/i.test(conditionText(c)),3,used);
    const early=take(c=>c.category==="FORECLOSURE_PREPAYMENT_CHARGE" && /(prepay|foreclos|pre-payment|prepayment)/i.test(conditionText(c)),3,used);
    const otherObligations=take(c=>c.category==="OTHER_FINANCIAL_OBLIGATION" && c.attention_flag,2-defaultItems.length,used);
    const leftover=take(c=>c.attention_flag && c.validation_status==="Verified",2,used);

    const uniquePairs=new Map<string,PossibleContradiction>();
    for(const pair of data.presentation?.potential_contradictions||data.inconsistencies){const key=[pair.clause_a_id,pair.clause_b_id].sort().join("::");if(!uniquePairs.has(key))uniquePairs.set(key,pair);}
    const clauseById=new Map(ranked.map(c=>[c.clause_id,c]));
    const checks=Array.from(uniquePairs.values()).flatMap(p=>{
      const a=clauseById.get(p.clause_a_id), b=clauseById.get(p.clause_b_id);
      const textA=p.clause_a_text||a?.original_text||"", textB=p.clause_b_text||b?.original_text||"";
      const ratesA=Array.from(textA.matchAll(/(\d+(?:\.\d+)?)\s*%/g),m=>m[1]);
      const ratesB=Array.from(textB.matchAll(/(\d+(?:\.\d+)?)\s*%/g),m=>m[1]);
      const bothRates=/\b(?:interest|rate|apr|benchmark|blr)\b/i.test(textA)&&/\b(?:interest|rate|apr|benchmark|blr)\b/i.test(textB);
      const bothEarlyCharges=/\b(?:foreclos\w*|pre.?pay\w*)\b/i.test(textA)&&/\b(?:foreclos\w*|pre.?pay\w*)\b/i.test(textB)&&/charg\w*/i.test(textA)&&/charg\w*/i.test(textB);
      const focusedA=bothRates?textA.match(/\brate of\s+([\d.]+)\s*%|\brate\s*[:=]\s*([\d.]+)\s*%/i)?.slice(1).find(Boolean):textA.match(/(?:foreclosure|part.?prepayment)\s+charges?[^%]{0,80}?([\d.]+)\s*%/i)?.[1];
      const focusedB=bothRates?textB.match(/\brate of\s+([\d.]+)\s*%|\brate\s*[:=]\s*([\d.]+)\s*%/i)?.slice(1).find(Boolean):textB.match(/(?:foreclosure|part.?prepayment)\s+charges?[^%]{0,80}?([\d.]+)\s*%/i)?.[1];
      const compareA=focusedA?[focusedA]:ratesA, compareB=focusedB?[focusedB]:ratesB;
      const ratesDiffer=compareA.some(x=>compareB.some(y=>Number(x)!==Number(y)));
      if(!ratesDiffer||(!bothRates&&!bothEarlyCharges))return [];
      const labelA=a?.clause_number?`Clause ${a.clause_number}`:a?.section_heading||"one section";
      const labelB=b?.clause_number?`Clause ${b.clause_number}`:b?.section_heading||"another section";
      const subject=bothRates?"interest rate":"early repayment charges";
      const message=`${labelA} lists ${compareA.map(value=>`${value}%`).join(", ")}, while ${labelB} lists ${compareB.map(value=>`${value}%`).join(", ")}. The ${subject} that applies is unclear. Please ask the lender to confirm. This is an automated flag for human review.`;
      return [{id:`possible-conflict-${p.clause_a_id}-${p.clause_b_id}`,text:message,review:true,
        sources:[{id:p.clause_a_id,page:p.clause_a_page},{id:p.clause_b_id,page:p.clause_b_page}],evidence:[textA,textB]} satisfies SummaryItem];
    }).slice(0,3);

    const output:SummarySection[]=[];
    if(loanItems.length)output.push({id:"loan",title:"Your loan and interest",items:loanItems});
    if(data.overview.loan_tenure||data.overview.emi||repayment.length)output.push({id:"repayments",title:"Your repayments",items:[...(data.overview.loan_tenure?[{id:"tenure",text:`The repayment period is ${data.overview.loan_tenure}.`,sources:source(tenureClause)}]:[{id:"tenure-missing",text:"The repayment duration was not available in the extracted agreement details.",sources:[]}]),...(data.overview.emi?[{id:"emi",text:`Your monthly EMI is ${data.overview.emi}.`,sources:source(emiClause)}]:[{id:"emi-missing",text:"The monthly EMI was not available in the extracted agreement details.",sources:[]}]),...repayment.map(c=>itemFrom(c))]});
    const chargeItems:SummaryItem[]=[];
    if(data.overview.processing_fee){const c=processing;if(c){used.add(c.clause_id);chargeItems.push(itemFrom(c));}else chargeItems.push({id:"processing-fee",text:`The processing fee is ${data.overview.processing_fee}.`,sources:[]});}
    chargeItems.push(...fee.filter(c=>c.clause_id!==processing?.clause_id).map(c=>itemFrom(c)),...late.map(c=>itemFrom(c)));
    if(chargeItems.length)output.push({id:"charges",title:"Fees and late payment charges",items:chargeItems});
    if(early.length)output.push({id:"early",title:"Paying the loan off early",items:early.map(c=>itemFrom(c))});
    const obligations=[...defaultItems,...otherObligations,...leftover];
    if(obligations.length)output.push({id:"obligations",title:"Important borrower obligations",items:obligations.map(c=>itemFrom(c))});
    if(checks.length)output.push({id:"checks",title:"Things to check",intro:"Automated checks have flagged these terms for human review. They may have an explanation elsewhere in the agreement and are not confirmed legal contradictions.",items:checks});
    return output;
  }, [data,ranked,principalClause,principalMatch,principalCurrency,rateClause,tenureClause,emiClause,processing]);

  const [selectedId,setSelectedId]=useState("");
  const [page,setPage]=useState(1);
  const summaryScrollRef=useRef<HTMLDivElement>(null);
  const viewerPanelRef=useRef<HTMLDivElement>(null);
  const narrationRef=useRef<NarrationState>("idle");
  const sessionRef=useRef(0);
  const chunkIndexRef=useRef(0);
  const chunksRef=useRef<string[]>([]);
  const currentUtterance=useRef<SpeechSynthesisUtterance|null>(null);
  const [narration,setNarration]=useState<NarrationState>("idle");
  const [narrationError,setNarrationError]=useState("");
  const [narrationChunk,setNarrationChunk]=useState(0);

  const selectedClause=useMemo(()=>data.conditions.find(c=>c.clause_id===selectedId)||data.presentation?.prioritized_findings.find(c=>c.clause_id===selectedId)||null,[data,selectedId]);
  const comparisonItems=sections.find(section=>section.id==="checks")?.items||[];
  const narrationText=useMemo(()=>["Your loan agreement, explained simply.",...sections.flatMap(section=>[section.title,...(section.intro?[section.intro]:[]),...section.items.map(item=>item.text)])].join(". "),[sections]);
  const allChunks=useMemo(()=>firstSentenceChunks(prepareSpeechText(narrationText)),[narrationText]);
  const updateNarration=(state:NarrationState)=>{narrationRef.current=state;setNarration(state);};
  const stopNarration=()=>{sessionRef.current+=1;window.speechSynthesis?.cancel();currentUtterance.current=null;chunkIndexRef.current=0;setNarrationChunk(0);updateNarration("idle");};
  const startChunk=(index:number,session:number)=>{
    if(session!==sessionRef.current)return;
    if(index>=chunksRef.current.length){currentUtterance.current=null;updateNarration("idle");return;}
    chunkIndexRef.current=index;setNarrationChunk(index);
    const utterance=new SpeechSynthesisUtterance(chunksRef.current[index]);
    const voices=window.speechSynthesis.getVoices();
    utterance.voice=voices.find(v=>/^en(-|_)/i.test(v.lang)&&v.localService)||voices.find(v=>/^en(-|_)/i.test(v.lang))||null;
    utterance.lang=utterance.voice?.lang||"en-US";
    utterance.onstart=()=>{if(session===sessionRef.current)updateNarration("playing");};
    utterance.onend=()=>{if(session===sessionRef.current)startChunk(index+1,session);};
    utterance.onerror=()=>{if(session===sessionRef.current){currentUtterance.current=null;updateNarration("idle");setNarrationError("Narration stopped unexpectedly. Please try playing the summary again.");}};
    currentUtterance.current=utterance;window.speechSynthesis.speak(utterance);
  };
  const playSummary=()=>{
    if(!("speechSynthesis" in window)){setNarrationError("Voice narration is not supported in this browser.");return;}
    setNarrationError("");
    if(narrationRef.current==="paused"){window.speechSynthesis.resume();updateNarration("playing");return;}
    window.speechSynthesis.cancel();sessionRef.current+=1;chunksRef.current=allChunks;chunkIndexRef.current=0;setNarrationChunk(0);updateNarration("playing");startChunk(0,sessionRef.current);
  };
  const pauseSummary=()=>{if(narrationRef.current==="playing"){window.speechSynthesis.pause();updateNarration("paused");}};
  useEffect(()=>()=>{sessionRef.current+=1;window.speechSynthesis?.cancel();},[]);

  const selectSource=(clauseId:string,sourcePage:number,fromPdf=false)=>{
    setSelectedId(clauseId);setPage(sourcePage);
    if(fromPdf) requestAnimationFrame(()=>summaryScrollRef.current?.querySelector<HTMLElement>(`[data-source-ids~="${CSS.escape(clauseId)}"]`)?.scrollIntoView({behavior:"smooth",block:"center"}));
  };
  const goToSource=(clauseId:string,sourcePage:number)=>{
    setActiveTab("summary");
    selectSource(clauseId,sourcePage);
    requestAnimationFrame(()=>viewerPanelRef.current?.scrollIntoView({behavior:"smooth",block:"nearest"}));
  };

  return <div className="min-h-screen bg-[#08141d] text-slate-100">
    <header className="sticky top-0 z-20 border-b border-slate-800 bg-[#0b1923]/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1500px] items-center justify-between gap-4 px-4 py-3 sm:px-6"><div className="flex min-w-0 items-center gap-3"><div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-teal-700/60 bg-[#102a36] text-sm font-bold text-teal-200">FC</div><div className="min-w-0"><h1 className="truncate text-sm font-semibold text-white sm:text-base">{data.filename}</h1><p className="mt-0.5 text-xs text-slate-400">Loan agreement · {data.total_pages} pages</p></div></div><button type="button" onClick={onReset} className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-500 hover:bg-slate-800"><ArrowLeft size={14}/> Another agreement</button></div>
    </header>
    <nav aria-label="Analysis views" className="border-b border-slate-800 bg-[#0b1923]">
      <div role="tablist" aria-label="Loan analysis tabs" className="mx-auto flex max-w-[1500px] gap-2 px-3 sm:px-5">
        <button id="loan-summary-tab" type="button" role="tab" aria-selected={activeTab==="summary"} aria-controls="loan-summary-panel" onClick={()=>setActiveTab("summary")} className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-medium transition ${activeTab==="summary"?"border-teal-400 text-teal-200":"border-transparent text-slate-400 hover:text-slate-200"}`}><FileText size={15}/>Loan Summary</button>
        <button id="graphs-tab" type="button" role="tab" aria-selected={activeTab==="graphs"} aria-controls="graphs-panel" onClick={()=>setActiveTab("graphs")} className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-medium transition ${activeTab==="graphs"?"border-teal-400 text-teal-200":"border-transparent text-slate-400 hover:text-slate-200"}`}><BarChart3 size={15}/>Graphs &amp; Comparison</button>
      </div>
    </nav>
    <main className="w-full px-3 py-3 sm:px-5 sm:py-4">
      {activeTab==="summary"?<div id="loan-summary-panel" role="tabpanel" aria-labelledby="loan-summary-tab" className="grid gap-4 xl:h-[calc(100dvh-148px)] xl:min-h-[620px] xl:grid-cols-[minmax(0,1.12fr)_minmax(410px,.88fr)]">
        <div ref={viewerPanelRef} className="min-w-0 xl:h-full"><PdfSourceViewer documentId={data.document_id} totalPages={data.total_pages} pages={data.pages} conditions={data.conditions} activePage={page} selectedClause={selectedClause} onPageChange={setPage} onSelectClause={c=>selectSource(c.clause_id,c.page_number,true)}/></div>
        <section aria-label="Complete simplified loan summary" className="flex min-h-[500px] min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-700 bg-[#0c1b25] shadow-xl shadow-black/20 xl:h-full">
          <header className="border-b border-slate-700 bg-[#10212c] p-5 sm:p-6"><p className="text-[11px] font-semibold uppercase tracking-[.19em] text-teal-300">Your loan agreement</p><h2 className="mt-1.5 text-xl font-semibold text-white sm:text-2xl">Explained simply</h2>
            <div className="mt-4 flex flex-wrap items-center gap-2"><button type="button" onClick={playSummary} disabled={!allChunks.length||narration==="playing"||!('speechSynthesis' in window)} className="inline-flex items-center gap-2 rounded-lg bg-teal-400 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-teal-300 disabled:cursor-default disabled:opacity-60">{!('speechSynthesis' in window)?<VolumeX size={16}/>:<Play size={16}/>} {narration==="paused"?"Resume summary":narration==="playing"?"Narration playing":"Listen to Your Loan Summary"}</button><button type="button" onClick={pauseSummary} disabled={narration!=="playing"} className="inline-flex items-center gap-2 rounded-lg border border-slate-600 px-3 py-2.5 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-40"><Pause size={15}/>Pause</button><button type="button" onClick={stopNarration} disabled={narration==="idle"} className="inline-flex items-center gap-2 rounded-lg border border-slate-600 px-3 py-2.5 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-40"><Square size={13}/>Stop</button></div>
            {narrationError&&<p role="alert" className="mt-3 text-xs text-amber-300">{narrationError}</p>}{narration!=="idle"&&<p aria-live="polite" className="mt-3 text-xs text-teal-200">{narration==="paused"?"Narration paused":"Reading the summary"} · Part {Math.min(narrationChunk+1,allChunks.length)} of {allChunks.length}</p>}
            {!('speechSynthesis' in window)&&<p role="status" className="mt-3 text-xs text-amber-200">Voice narration is not supported in this browser.</p>}
          </header>
          <div ref={summaryScrollRef} className="min-h-0 flex-1 overflow-y-auto px-5 sm:px-6">
            <p className="border-b border-slate-800 py-4 text-sm leading-6 text-slate-300">This plain English guide brings together the key payment terms, borrower responsibilities, and points that may need a closer look. Follow any source link to see the matching page in the agreement.</p>
            {sections.map((section,index)=><section key={section.id} className="border-b border-slate-800 py-4 last:border-0" aria-labelledby={`section-${section.id}`}><div className="flex items-baseline gap-2"><span className="text-[11px] font-semibold text-teal-300">{index+1}.</span><h3 id={`section-${section.id}`} className="text-sm font-semibold text-white">{section.title}</h3></div>{section.intro&&<p className="mt-2 text-xs leading-5 text-amber-200">{section.intro}</p>}
              <div className="mt-2 space-y-2.5">{section.items.map(item=><article key={item.id} data-source-ids={item.sources.map(s=>s.id).join(" ")} className={`rounded-md transition-colors ${item.sources.some(s=>s.id===selectedId)?"bg-teal-950/40 -mx-2 px-2 py-1.5 ring-1 ring-teal-800/70":""}`}><p className={`text-sm leading-6 ${item.review?"text-amber-100":"text-slate-300"}`}>{item.review&&<span className="mr-1.5 rounded border border-amber-800 bg-amber-950/40 px-1.5 py-0.5 align-middle text-[9px] font-semibold uppercase tracking-wide text-amber-200">Review</span>}{item.text}</p>{item.sources.length>0&&<div className="mt-1 flex flex-wrap gap-x-2 gap-y-1">{item.sources.map((s,i)=><button key={`${s.id}-${i}`} type="button" onClick={()=>goToSource(s.id,s.page)} className="text-[11px] font-medium text-teal-300 underline decoration-teal-800 underline-offset-2 hover:text-teal-100">{item.sources.length>1?(i===0?"First source":"Second source"):"Source"} · page {s.page}</button>)}</div>}{item.evidence&&<details className="mt-1"><summary className="cursor-pointer text-[10px] text-slate-500">View the two source statements</summary><div className="mt-1.5 space-y-1.5">{item.evidence.map((text,i)=><p key={i} className="border-l border-slate-700 pl-2 text-[11px] leading-5 text-slate-400">{text}</p>)}</div></details>}</article>)}</div>
            </section>)}
            {sections.length===0&&<p className="py-8 text-sm text-slate-400">There is not enough validated financial information to prepare a borrower summary for this document.</p>}
          </div>
          <footer className="border-t border-slate-700 bg-[#0b1923] px-5 py-3 text-[10px] leading-4 text-slate-500 sm:px-6">{data.disclaimer} {narration!=="idle"&&"Narration reads this summary only; it does not read the original legal clauses."}</footer>
        </section>
      </div>:<section id="graphs-panel" role="tabpanel" aria-labelledby="graphs-tab" className="mx-auto max-w-[1500px] space-y-6">
        <header><h2 className="text-lg font-semibold text-white">Financial graphs and comparison</h2><p className="mt-1 text-sm text-slate-400">Figures and rates below come from the uploaded agreement. Select a bar or source page to inspect its original clause.</p></header>
        <Suspense fallback={<p role="status" className="rounded-xl border border-slate-700 bg-[#0c1b25] p-5 text-sm text-slate-400">Loading financial charts…</p>}><FinancialCharts charts={data.charts} onSelectClauseId={goToSource}/></Suspense>
        <section className="rounded-2xl border border-slate-700 bg-[#0c1b25] p-5 sm:p-6" aria-labelledby="comparison-heading">
          <h3 id="comparison-heading" className="text-base font-semibold text-white">Financial terms to compare</h3>
          {comparisonItems.length===0?<p className="mt-3 text-sm leading-6 text-slate-400">The analysis did not identify a material difference between comparable financial percentages. This does not replace a full review of the agreement.</p>:<div className="mt-3 divide-y divide-slate-800">{comparisonItems.map(item=><article key={item.id} className="py-4 first:pt-1 last:pb-1"><p className="text-sm leading-6 text-amber-100"><span className="mr-2 rounded border border-amber-800 bg-amber-950/40 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-amber-200">Review</span>{item.text}</p><div className="mt-2 flex flex-wrap gap-2">{item.sources.map((s,i)=><button key={s.id} type="button" onClick={()=>goToSource(s.id,s.page)} className="text-xs font-medium text-teal-300 underline decoration-teal-800 underline-offset-2 hover:text-teal-100">{i===0?"First source":"Second source"} · page {s.page}</button>)}</div></article>)}</div>}
        </section>
      </section>}
    </main>
  </div>;
};

export default AnalysisDashboard;
