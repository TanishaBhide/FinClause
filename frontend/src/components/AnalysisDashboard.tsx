import React, { Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, BarChart3, FileText, Pause, Play, Square, VolumeX } from "lucide-react";
import type { AnalysisResponse, FinancialCondition, PossibleContradiction } from "../types/analysis";
import { PdfSourceViewer } from "./PdfSourceViewer";
import { translateSummary } from "../api/client";
const FinancialCharts = lazy(() => import("./FinancialCharts").then(module => ({ default: module.FinancialCharts })));

interface AnalysisDashboardProps { data: AnalysisResponse; onReset: () => void; }
type NarrationState = "idle" | "playing" | "paused";
interface SummaryItem { id: string; text: string; sources: Array<{ id: string; page: number }>; review?: boolean; evidence?: string[]; translation_warning?: string; }
interface SummarySection { id: string; title: string; intro?: string; items: SummaryItem[]; }
type UiLanguage = "en" | "hi" | "kn";
const translatedSummaryCache = new Map<string, SummarySection[]>();
const translationInFlight = new Map<string, { promise: Promise<SummarySection[]>; controller: AbortController; consumers: number }>();
const stableSummaryHash = (value: string) => {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) hash = Math.imul(hash ^ value.charCodeAt(index), 16777619);
  return (hash >>> 0).toString(36);
};
// Two-phase translation: the visible summary first, then the collapsed source statements ("evidence").
// When the second phase finishes, listeners swap the full version in without any loading state.
type TranslationUpgradeListener = (target: { documentId: string; language: "hi" | "kn"; signature: string }, sections: SummarySection[]) => void;
const translationUpgradeListeners = new Set<TranslationUpgradeListener>();
const translationUpgrades = new Set<string>();
const hasEvidence = (sections: SummarySection[]) => sections.some(section => section.items.some(item => (item.evidence?.length ?? 0) > 0));
const upgradeWithEvidence = (key: string, documentId: string, language: "hi" | "kn", signature: string, sections: SummarySection[]) => {
  if (translationUpgrades.has(key) || !hasEvidence(sections)) return;
  translationUpgrades.add(key);
  translateSummary(documentId, language, sections, undefined, true)
    .then(result => {
      const full = result as SummarySection[];
      translatedSummaryCache.set(key, full);
      translationUpgradeListeners.forEach(listener => listener({ documentId, language, signature }, full));
    })
    .catch(() => { translationUpgrades.delete(key); /* keep the summary; source statements stay in English */ });
};
// withEvidence=false is used by the background prefetch: it prepares only the visible summary, and the
// long source statements are translated only for a language the reader actually opens (saves tokens).
const loadTranslation = (documentId: string, language: "hi" | "kn", signature: string, sections: SummarySection[], withEvidence = true) => {
  const key = `${documentId}:${language}:${signature}`;
  const cached = translatedSummaryCache.get(key);
  if (cached) return { promise: Promise.resolve(cached), release: () => undefined };
  const pending = translationInFlight.get(key);
  if (pending) {
    pending.consumers += 1;
    return { promise: pending.promise, release: () => releaseTranslation(key, pending) };
  }
  const controller = new AbortController();
  const entry = { promise: Promise.resolve([] as SummarySection[]), controller, consumers: 1 };
  entry.promise = translateSummary(documentId, language, sections, controller.signal, !hasEvidence(sections))
    .then(result => {
      const translated = result as SummarySection[];
      if (!translatedSummaryCache.has(key)) translatedSummaryCache.set(key, translated);
      if (withEvidence) upgradeWithEvidence(key, documentId, language, signature, sections);
      return translatedSummaryCache.get(key) ?? translated;
    })
    .finally(() => { if (translationInFlight.get(key) === entry) translationInFlight.delete(key); });
  translationInFlight.set(key, entry);
  return { promise: entry.promise, release: () => releaseTranslation(key, entry) };
};
const releaseTranslation = (key: string, entry: { promise: Promise<SummarySection[]>; controller: AbortController; consumers: number }) => {
  entry.consumers = Math.max(0, entry.consumers - 1);
  if (entry.consumers === 0) queueMicrotask(() => {
    if (entry.consumers === 0 && translationInFlight.get(key) === entry) {
      translationInFlight.delete(key);
      entry.controller.abort();
    }
  });
};
const labels = {
  en: { summary:"Loan Summary", graphs:"Graphs & Comparison", listen:"Listen to Your Loan Summary", play:"Play", pause:"Pause", resume:"Resume", stop:"Stop", amount:"Loan amount", interest:"Interest rate", period:"Repayment period", emi:"Monthly EMI", fee:"Processing fee", conditions:"Important conditions", checks:"Things You Should Check", source:"Source", first:"First source", second:"Second source", page:"page", review:"Review", loading:"Preparing translation; the current summary stays visible.", error:"Translation is unavailable. Showing English summary.", guide:"This plain English guide brings together the key payment terms, borrower responsibilities, and points that may need a closer look. Follow any source link to see the matching page in the agreement.", intro:"Your loan agreement, explained simply.", fees:"Fees and late payment charges", repay:"Your repayments", loan:"Your loan and interest", early:"Paying the loan off early", obligations:"Important borrower obligations", things:"Things to check", noData:"There is not enough validated financial information to prepare a borrower summary for this document.", graphsTitle:"Financial graphs and comparison", graphsDesc:"Figures and rates below come from the uploaded agreement. Select a bar or source page to inspect its original clause.", compare:"Financial terms to compare", noCompare:"The analysis did not identify a material difference between comparable financial percentages. This does not replace a full review of the agreement.", chartLoading:"Loading financial charts…", narrationUnavailable:"Voice narration is not supported in this browser.", noVoice:"A {language} voice is not available in this browser. You can still read the translated summary.", langName:"English", reading:"Reading the summary", paused:"Narration paused", sourceStatements:"View the two source statements", another:"Another agreement", agreement:"Loan agreement", warning:"The translated financial values could not be validated. Please check this section against the English summary.", disclaimer:"FinClause extracts and organizes loan terms for human review. Automated classifications, explanations, and contradiction flags are not legal advice or legally conclusive." },
  hi: { summary:"लोन का सारांश", graphs:"ग्राफ़ और तुलना", listen:"अपने लोन का सारांश सुनें", play:"चलाएँ", pause:"रोकें", resume:"फिर से चलाएँ", stop:"बंद करें", amount:"लोन की राशि", interest:"ब्याज दर", period:"चुकाने की अवधि", emi:"मासिक EMI", fee:"प्रोसेसिंग फीस", conditions:"ज़रूरी शर्तें", checks:"इन बातों की जाँच करें", source:"स्रोत", first:"पहला स्रोत", second:"दूसरा स्रोत", page:"पेज", review:"जाँचें", loading:"हिंदी अनुवाद तैयार हो रहा है; अभी मौजूदा सारांश दिख रहा है।", error:"अनुवाद उपलब्ध नहीं है। अंग्रेज़ी सारांश दिखाया जा रहा है।", guide:"इस आसान भाषा की गाइड में भुगतान की ज़रूरी शर्तें, उधार लेने वाले की ज़िम्मेदारियाँ और वे बातें शामिल हैं जिनकी और जाँच करनी चाहिए। स्रोत लिंक से समझौते का संबंधित पेज देखें।", intro:"आपका लोन समझौता, आसान भाषा में।", fees:"फीस और देर से भुगतान के शुल्क", repay:"आपका भुगतान", loan:"आपका लोन और ब्याज", early:"समय से पहले लोन चुकाना", obligations:"उधार लेने वाले की ज़रूरी ज़िम्मेदारियाँ", things:"जाँचने वाली बातें", noData:"इस दस्तावेज़ की जाँची हुई जानकारी से सारांश तैयार नहीं हो सका।", graphsTitle:"वित्तीय ग्राफ़ और तुलना", graphsDesc:"नीचे दिए आँकड़े और दरें अपलोड किए गए समझौते से हैं। मूल शर्त देखने के लिए बार या स्रोत पेज चुनें।", compare:"तुलना करने लायक वित्तीय शर्तें", noCompare:"विश्लेषण में मिलती-जुलती वित्तीय दरों के बीच कोई बड़ा अंतर नहीं मिला। फिर भी पूरा समझौता पढ़ना ज़रूरी है।", chartLoading:"वित्तीय चार्ट लोड हो रहे हैं…", narrationUnavailable:"इस ब्राउज़र में आवाज़ सुनाने की सुविधा नहीं है।", noVoice:"इस ब्राउज़र में {language} आवाज़ उपलब्ध नहीं है। आप अनुवाद पढ़ सकते हैं।", langName:"हिंदी", reading:"सारांश पढ़ा जा रहा है", paused:"आवाज़ रुकी हुई है", sourceStatements:"दोनों स्रोतों के वाक्य देखें", another:"दूसरा समझौता", agreement:"लोन समझौता", warning:"अनुवाद में वित्तीय आँकड़ों की पुष्टि नहीं हो सकी। इस हिस्से को अंग्रेज़ी सारांश से मिलाकर देखें।", disclaimer:"FinClause लोन की शर्तों को मानवीय समीक्षा के लिए निकालकर व्यवस्थित करता है। स्वचालित वर्गीकरण, व्याख्या और विरोधाभास के संकेत कानूनी सलाह या अंतिम कानूनी निष्कर्ष नहीं हैं।" },
  kn: { summary:"ಸಾಲದ ಸಾರಾಂಶ", graphs:"ಗ್ರಾಫ್‌ಗಳು ಮತ್ತು ಹೋಲಿಕೆ", listen:"ನಿಮ್ಮ ಸಾಲದ ಸಾರಾಂಶವನ್ನು ಕೇಳಿ", play:"ಚಲಾಯಿಸಿ", pause:"ವಿರಾಮ", resume:"ಮುಂದುವರಿಸಿ", stop:"ನಿಲ್ಲಿಸಿ", amount:"ಸಾಲದ ಮೊತ್ತ", interest:"ಬಡ್ಡಿ ದರ", period:"ಮರುಪಾವತಿ ಅವಧಿ", emi:"ತಿಂಗಳ EMI", fee:"ಪ್ರೊಸೆಸಿಂಗ್ ಶುಲ್ಕ", conditions:"ಮುಖ್ಯ ಷರತ್ತುಗಳು", checks:"ನೀವು ಪರಿಶೀಲಿಸಬೇಕಾದವು", source:"ಮೂಲ", first:"ಮೊದಲ ಮೂಲ", second:"ಎರಡನೇ ಮೂಲ", page:"ಪುಟ", review:"ಪರಿಶೀಲಿಸಿ", loading:"ಕನ್ನಡ ಅನುವಾದ ಸಿದ್ಧವಾಗುತ್ತಿದೆ; ಈಗಿರುವ ಸಾರಾಂಶ ಕಾಣಿಸುತ್ತಿದೆ.", error:"ಅನುವಾದ ಲಭ್ಯವಿಲ್ಲ. ಇಂಗ್ಲಿಷ್ ಸಾರಾಂಶವನ್ನು ತೋರಿಸಲಾಗುತ್ತಿದೆ.", guide:"ಈ ಸರಳ ಮಾರ್ಗದರ್ಶಿಯಲ್ಲಿ ಮುಖ್ಯ ಪಾವತಿ ಷರತ್ತುಗಳು, ಸಾಲಗಾರರ ಜವಾಬ್ದಾರಿಗಳು ಮತ್ತು ಹೆಚ್ಚು ಗಮನಿಸಬೇಕಾದ ಅಂಶಗಳಿವೆ. ಒಪ್ಪಂದದ ಸಂಬಂಧಿತ ಪುಟ ನೋಡಲು ಮೂಲದ ಲಿಂಕ್ ಆಯ್ಕೆಮಾಡಿ.", intro:"ನಿಮ್ಮ ಸಾಲದ ಒಪ್ಪಂದ, ಸರಳವಾಗಿ ವಿವರಿಸಲಾಗಿದೆ.", fees:"ಶುಲ್ಕಗಳು ಮತ್ತು ತಡ ಪಾವತಿ ದಂಡಗಳು", repay:"ನಿಮ್ಮ ಮರುಪಾವತಿಗಳು", loan:"ನಿಮ್ಮ ಸಾಲ ಮತ್ತು ಬಡ್ಡಿ", early:"ಸಾಲವನ್ನು ಮುಂಚಿತವಾಗಿ ತೀರಿಸುವುದು", obligations:"ಸಾಲಗಾರರ ಮುಖ್ಯ ಜವಾಬ್ದಾರಿಗಳು", things:"ಪರಿಶೀಲಿಸಬೇಕಾದ ಅಂಶಗಳು", noData:"ಈ ದಾಖಲೆಯ ಪರಿಶೀಲಿತ ಹಣಕಾಸು ಮಾಹಿತಿಯಿಂದ ಸಾರಾಂಶ ಸಿದ್ಧಪಡಿಸಲಾಗಲಿಲ್ಲ.", graphsTitle:"ಹಣಕಾಸಿನ ಗ್ರಾಫ್‌ಗಳು ಮತ್ತು ಹೋಲಿಕೆ", graphsDesc:"ಕೆಳಗಿನ ಅಂಕಿ ಅಂಶಗಳು ಮತ್ತು ದರಗಳು ಅಪ್‌ಲೋಡ್ ಮಾಡಿದ ಒಪ್ಪಂದದಿಂದ ಬಂದಿವೆ. ಮೂಲ ಷರತ್ತನ್ನು ನೋಡಲು ಬಾರ್ ಅಥವಾ ಮೂಲ ಪುಟ ಆಯ್ಕೆಮಾಡಿ.", compare:"ಹೋಲಿಸಬೇಕಾದ ಹಣಕಾಸಿನ ಷರತ್ತುಗಳು", noCompare:"ಹೋಲಿಸಬಹುದಾದ ಹಣಕಾಸಿನ ಶೇಕಡಾವಾರುಗಳಲ್ಲಿ ಗಮನಾರ್ಹ ವ್ಯತ್ಯಾಸ ಕಂಡುಬಂದಿಲ್ಲ. ಆದರೂ ಸಂಪೂರ್ಣ ಒಪ್ಪಂದ ಪರಿಶೀಲಿಸಿ.", chartLoading:"ಹಣಕಾಸಿನ ಚಾರ್ಟ್‌ಗಳು ಲೋಡ್ ಆಗುತ್ತಿವೆ…", narrationUnavailable:"ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಧ್ವನಿ ಓದುವಿಕೆ ಲಭ್ಯವಿಲ್ಲ.", noVoice:"ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ {language} ಧ್ವನಿ ಲಭ್ಯವಿಲ್ಲ. ಅನುವಾದಿತ ಸಾರಾಂಶವನ್ನು ಓದಬಹುದು.", langName:"ಕನ್ನಡ", reading:"ಸಾರಾಂಶ ಓದಲಾಗುತ್ತಿದೆ", paused:"ಧ್ವನಿ ವಿರಾಮದಲ್ಲಿದೆ", sourceStatements:"ಎರಡೂ ಮೂಲ ವಾಕ್ಯಗಳನ್ನು ನೋಡಿ", another:"ಮತ್ತೊಂದು ಒಪ್ಪಂದ", agreement:"ಸಾಲದ ಒಪ್ಪಂದ", warning:"ಅನುವಾದದಲ್ಲಿನ ಹಣಕಾಸಿನ ಅಂಕಿಗಳನ್ನು ಪರಿಶೀಲಿಸಲಾಗಲಿಲ್ಲ. ಈ ಭಾಗವನ್ನು ಇಂಗ್ಲಿಷ್ ಸಾರಾಂಶದೊಂದಿಗೆ ಪರಿಶೀಲಿಸಿ.", disclaimer:"FinClause ಸಾಲದ ಷರತ್ತುಗಳನ್ನು ಮಾನವ ಪರಿಶೀಲನೆಗಾಗಿ ಹೊರತೆಗೆದು ಜೋಡಿಸುತ್ತದೆ. ಸ್ವಯಂಚಾಲಿತ ವರ್ಗೀಕರಣ, ವಿವರಣೆ ಮತ್ತು ವಿರೋಧಾಭಾಸದ ಸೂಚನೆಗಳು ಕಾನೂನು ಸಲಹೆ ಅಥವಾ ಅಂತಿಮ ಕಾನೂನು ನಿರ್ಣಯವಲ್ಲ." },
} as const;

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
const prepareSpeechText = (text: string, language: UiLanguage) => {
  const rupeeWord = language === "hi" ? "रुपये" : language === "kn" ? "ರೂಪಾಯಿ" : "rupees";
  const percentWord = language === "hi" ? "प्रतिशत" : language === "kn" ? "ಶೇಕಡಾ" : "percent";
  return text.replace(/\u20b9\s*([\d,]+(?:\.\d+)?)/g, `$1 ${rupeeWord}`)
    .replace(/\bINR\b/gi, rupeeWord)
    .replace(/(\d+(?:\.\d+)?)\s*%/g, `$1 ${percentWord}`);
};
const firstSentenceChunks = (text: string) => {
  const sentences = text.match(/[^.!?।]+[.!?।]+|[^.!?।]+$/g)?.map(s => s.trim()).filter(Boolean) || [text];
  return sentences.flatMap(sentence => {
    if (sentence.length <= 220) return [sentence];
    const words = sentence.split(/\s+/); const chunks: string[] = []; let current = "";
    for (const word of words) { if (current && `${current} ${word}`.length > 220) { chunks.push(current); current = word; } else current = current ? `${current} ${word}` : word; }
    if (current) chunks.push(current); return chunks;
  });
};

export const AnalysisDashboard: React.FC<AnalysisDashboardProps> = ({ data, onReset }) => {
  const [activeTab, setActiveTab] = useState<"summary" | "graphs">("summary");
  const [language, setLanguage] = useState<UiLanguage>("en");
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
  const principalAmount = principalClause?.original_text.match(/sanctioned amount\s*(?:\(principal\))?\s*[:\-]?\s*(?:\u20b9|Rs\.?\s*)?([\d,]+(?:\.\d+)?)/i)?.[1] ?? null;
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
    else if(principalClause){used.add(principalClause.clause_id);loanItems.push({id:`principal-${principalClause.clause_id}`,text:principalAmount?`The agreement lists a loan principal of ${principalCurrency||""}${principalAmount}.`:principalClause.explanation.trim(),sources:source(principalClause)});}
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
  }, [data,ranked,principalClause,principalAmount,principalCurrency,rateClause,tenureClause,emiClause,processing]);

  const summarySignature = useMemo(() => stableSummaryHash(JSON.stringify(sections)), [sections]);
  const [displayLanguage, setDisplayLanguage] = useState<UiLanguage>("en");
  const [translatedSections, setTranslatedSections] = useState<Record<string, SummarySection[]>>({});
  const [translationState, setTranslationState] = useState<{ language: "hi" | "kn"; status: "loading" | "error"; detail?: string } | null>(null);
  const visibleLanguage = displayLanguage !== "en" && !translatedSections[`${displayLanguage}:${summarySignature}`] ? "en" : displayLanguage;
  const ui = labels[visibleLanguage];
  const translationStatus = language === "en" ? "ready" : translatedSections[`${language}:${summarySignature}`] ? "ready" : translationState?.language === language ? translationState.status : "idle";
  useEffect(() => {
    if (language === "en") { setDisplayLanguage("en"); return; }
    const key = `${data.document_id}:${language}:${summarySignature}`;
    const cached = translatedSummaryCache.get(key);
    if (cached) {
      setTranslatedSections(previous => previous[`${language}:${summarySignature}`] === cached ? previous : { ...previous, [`${language}:${summarySignature}`]: cached });
      setDisplayLanguage(language);
      setTranslationState(previous => previous?.language === language && previous.status === "loading" ? null : previous);
      upgradeWithEvidence(key, data.document_id, language, summarySignature, sections);  // prefetched summary: add source statements now
      return;
    }
    let current = true;
    setTranslationState(previous => previous?.language === language && previous.status === "loading" ? previous : { language, status: "loading" });
    const request = loadTranslation(data.document_id, language, summarySignature, sections);
    request.promise
      .then(result => {
        if (!current) return;
        setTranslatedSections(previous => previous[`${language}:${summarySignature}`] === result ? previous : { ...previous, [`${language}:${summarySignature}`]: result });
        setDisplayLanguage(language);
        setTranslationState(previous => previous?.language === language ? null : previous);
        upgradeWithEvidence(key, data.document_id, language, summarySignature, sections);
      })
      .catch((error: unknown) => { if (current) { setDisplayLanguage("en"); setTranslationState({ language, status: "error", detail: error instanceof Error ? error.message : undefined }); } });
    return () => { current = false; request.release(); };
  }, [data.document_id, language, sections, summarySignature]);
  // Swap in the version with translated source statements as soon as phase two finishes.
  useEffect(() => {
    const listener: TranslationUpgradeListener = ({ documentId, language: lang, signature }, full) => {
      if (documentId !== data.document_id || signature !== summarySignature) return;
      setTranslatedSections(previous => ({ ...previous, [`${lang}:${signature}`]: full }));
    };
    translationUpgradeListeners.add(listener);
    return () => { translationUpgradeListeners.delete(listener); };
  }, [data.document_id, summarySignature]);
  // Prefetch Hindi, then Kannada, shortly after the English summary is on screen, so switching
  // language is normally instant. The backend caches every translated sentence, so this costs
  // Sarvam credits only once per new sentence. Disable with VITE_TRANSLATION_PREFETCH=false.
  useEffect(() => {
    if (import.meta.env.VITE_TRANSLATION_PREFETCH === "false" || sections.length === 0) return;
    let cancelled = false;
    const releases: Array<() => void> = [];
    const prefetch = (languages: Array<"hi" | "kn">) => {
      const [next, ...rest] = languages;
      if (cancelled || !next) return;
      const request = loadTranslation(data.document_id, next, summarySignature, sections, false);
      releases.push(request.release);
      request.promise.catch(() => undefined).finally(() => prefetch(rest));
    };
    const timer = window.setTimeout(() => prefetch(["hi", "kn"]), 800);
    return () => { cancelled = true; window.clearTimeout(timer); releases.forEach(release => release()); };
  }, [data.document_id, sections, summarySignature]);
  const displaySections = visibleLanguage === "en" ? sections : translatedSections[`${visibleLanguage}:${summarySignature}`] || sections;
  const localizedTitle = (id: string, fallback: string) => ({ loan:ui.loan, repayments:ui.repay, charges:ui.fees, early:ui.early, obligations:ui.obligations, checks:ui.things }[id] || fallback);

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
  const comparisonItems=displaySections.find(section=>section.id==="checks")?.items||[];
  const narrationText=useMemo(()=>[ui.intro,...displaySections.flatMap(section=>[section.title,...(section.intro?[section.intro]:[]),...section.items.map(item=>item.text)])].join(". "),[displaySections,ui]);
  const allChunks=useMemo(()=>firstSentenceChunks(prepareSpeechText(narrationText,visibleLanguage)),[narrationText,visibleLanguage]);
  const updateNarration=(state:NarrationState)=>{narrationRef.current=state;setNarration(state);};
  const stopNarration=()=>{sessionRef.current+=1;window.speechSynthesis?.cancel();currentUtterance.current=null;chunkIndexRef.current=0;setNarrationChunk(0);updateNarration("idle");};
  const startChunk=(index:number,session:number)=>{
    if(session!==sessionRef.current)return;
    if(index>=chunksRef.current.length){currentUtterance.current=null;updateNarration("idle");return;}
    chunkIndexRef.current=index;setNarrationChunk(index);
    const utterance=new SpeechSynthesisUtterance(chunksRef.current[index]);
    const voicePrefix = visibleLanguage === "hi" ? /^hi(-|_)/i : visibleLanguage === "kn" ? /^kn(-|_)/i : /^en(-|_)/i;
    const voices=window.speechSynthesis.getVoices();
    const voice=visibleLanguage === "en"
      ? voices.find(v=>/^en-IN$/i.test(v.lang)&&v.localService)||voices.find(v=>/^en-IN$/i.test(v.lang))||voices.find(v=>voicePrefix.test(v.lang)&&v.localService)||voices.find(v=>voicePrefix.test(v.lang))
      : voices.find(v=>voicePrefix.test(v.lang)&&v.localService)||voices.find(v=>voicePrefix.test(v.lang));
    if (!voice) { currentUtterance.current=null; updateNarration("idle"); setNarrationError(ui.noVoice.replace("{language}", ui.langName)); return; }
    utterance.voice=voice;
    utterance.lang=voice.lang;
    utterance.onstart=()=>{if(session===sessionRef.current)updateNarration("playing");};
    utterance.onend=()=>{if(session===sessionRef.current)startChunk(index+1,session);};
    utterance.onerror=()=>{if(session===sessionRef.current){currentUtterance.current=null;updateNarration("idle");setNarrationError(visibleLanguage==="hi"?"आवाज़ रुक गई। कृपया सारांश फिर से चलाएँ।":visibleLanguage==="kn"?"ಧ್ವನಿ ನಿಂತಿದೆ. ದಯವಿಟ್ಟು ಸಾರಾಂಶವನ್ನು ಮತ್ತೆ ಚಲಾಯಿಸಿ.":"Narration stopped unexpectedly. Please try playing the summary again.");}};
    currentUtterance.current=utterance;window.speechSynthesis.speak(utterance);
  };
  const playSummary=async()=>{
    if(!("speechSynthesis" in window)){setNarrationError("Voice narration is not supported in this browser.");return;}
    setNarrationError("");
    if (language !== visibleLanguage || translationStatus !== "ready") { setNarrationError(labels[language].error); return; }
    if(narrationRef.current==="paused"){window.speechSynthesis.resume();updateNarration("playing");return;}
    const requestLanguage = visibleLanguage;
    const requestSession = sessionRef.current + 1;
    sessionRef.current = requestSession;
    if (!window.speechSynthesis.getVoices().length) {
      await new Promise<void>(resolve => {
        const timer = window.setTimeout(resolve, 1500);
        window.speechSynthesis.onvoiceschanged = () => { window.clearTimeout(timer); resolve(); };
      });
    }
    if (requestSession !== sessionRef.current || requestLanguage !== visibleLanguage || requestLanguage !== language) return;
    window.speechSynthesis.cancel();chunksRef.current=allChunks;chunkIndexRef.current=0;setNarrationChunk(0);updateNarration("playing");startChunk(0,requestSession);
  };
  useEffect(() => { stopNarration(); }, [language]);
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
      <div className="mx-auto flex max-w-[1500px] items-center justify-between gap-4 px-4 py-3 sm:px-6"><div className="flex min-w-0 items-center gap-3"><div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-teal-700/60 bg-[#102a36] text-sm font-bold text-teal-200">FC</div><div className="min-w-0"><h1 className="truncate text-sm font-semibold text-white sm:text-base">{data.filename}</h1><p className="mt-0.5 text-xs text-slate-400">{ui.agreement} · {data.total_pages} {ui.page}{language==="en"?"s":""}</p></div></div><button type="button" onClick={onReset} className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-300 transition hover:border-slate-500 hover:bg-slate-800"><ArrowLeft size={14}/> {ui.another}</button></div>
    </header>
    <nav aria-label="Analysis views" className="border-b border-slate-800 bg-[#0b1923]">
      <div role="tablist" aria-label="Loan analysis tabs" className="mx-auto flex max-w-[1500px] gap-2 px-3 sm:px-5">
        <button id="loan-summary-tab" type="button" role="tab" aria-selected={activeTab==="summary"} aria-controls="loan-summary-panel" onClick={()=>setActiveTab("summary")} className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-medium transition ${activeTab==="summary"?"border-teal-400 text-teal-200":"border-transparent text-slate-400 hover:text-slate-200"}`}><FileText size={15}/>{ui.summary}</button>
        <button id="graphs-tab" type="button" role="tab" aria-selected={activeTab==="graphs"} aria-controls="graphs-panel" onClick={()=>setActiveTab("graphs")} className={`inline-flex items-center gap-2 border-b-2 px-4 py-3 text-sm font-medium transition ${activeTab==="graphs"?"border-teal-400 text-teal-200":"border-transparent text-slate-400 hover:text-slate-200"}`}><BarChart3 size={15}/>{ui.graphs}</button>
      </div>
    </nav>
    <main className="w-full px-3 py-3 sm:px-5 sm:py-4">
      {activeTab==="summary"?<div id="loan-summary-panel" role="tabpanel" aria-labelledby="loan-summary-tab" className="grid gap-4 xl:h-[calc(100dvh-148px)] xl:min-h-[620px] xl:grid-cols-[minmax(0,1.12fr)_minmax(410px,.88fr)]">
        <div ref={viewerPanelRef} className="min-w-0 xl:h-full"><PdfSourceViewer documentId={data.document_id} totalPages={data.total_pages} pages={data.pages} conditions={data.conditions} activePage={page} selectedClause={selectedClause} onPageChange={setPage} onSelectClause={c=>selectSource(c.clause_id,c.page_number,true)}/></div>
        <section aria-label="Complete simplified loan summary" className="flex min-h-[500px] min-w-0 flex-col overflow-hidden rounded-2xl border border-slate-700 bg-[#0c1b25] shadow-xl shadow-black/20 xl:h-full">
          <header className="border-b border-slate-700 bg-[#10212c] p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-[11px] font-semibold uppercase tracking-[.19em] text-teal-300">{ui.agreement}</p><h2 className="mt-1.5 text-xl font-semibold text-white sm:text-2xl">{ui.summary}</h2></div><div role="group" aria-label="Language" className="inline-flex rounded-lg border border-slate-600 bg-[#0b1923] p-1">{([["en","English"],["hi","हिंदी"],["kn","ಕನ್ನಡ"]] as const).map(([code,name])=><button key={code} type="button" aria-pressed={language===code} onClick={()=>setLanguage(code)} className={`rounded-md px-2.5 py-1.5 text-xs font-medium transition ${language===code?"bg-teal-400 text-slate-950":"text-slate-300 hover:bg-slate-800"}`}>{name}</button>)}</div></div>
            <div className="mt-4 flex flex-wrap items-center gap-2"><button type="button" onClick={playSummary} disabled={!allChunks.length||narration==="playing"||!('speechSynthesis' in window)||translationStatus==="loading"||language!==visibleLanguage} className="inline-flex items-center gap-2 rounded-lg bg-teal-400 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-teal-300 disabled:cursor-default disabled:opacity-60">{!('speechSynthesis' in window)?<VolumeX size={16}/>:<Play size={16}/>} {narration==="paused"?ui.resume:narration==="playing"?ui.reading:ui.listen}</button><button type="button" onClick={pauseSummary} disabled={narration!=="playing"} className="inline-flex items-center gap-2 rounded-lg border border-slate-600 px-3 py-2.5 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-40"><Pause size={15}/>{ui.pause}</button><button type="button" onClick={stopNarration} disabled={narration==="idle"} className="inline-flex items-center gap-2 rounded-lg border border-slate-600 px-3 py-2.5 text-sm text-slate-200 hover:bg-slate-800 disabled:opacity-40"><Square size={13}/>{ui.stop}</button></div>
            {translationStatus==="loading"&&<p role="status" className="mt-3 text-xs text-teal-200">{labels[language].loading}</p>}{translationStatus==="error"&&<p role="alert" className="mt-3 text-xs text-amber-300">{labels[language].error}{translationState?.detail?<span className="block mt-1 text-amber-200/80">{translationState.detail}</span>:null}</p>}
            {narrationError&&<p role="alert" className="mt-3 text-xs text-amber-300">{narrationError}</p>}{narration!=="idle"&&<p aria-live="polite" className="mt-3 text-xs text-teal-200">{narration==="paused"?ui.paused:ui.reading} · {visibleLanguage==="hi"?"भाग":visibleLanguage==="kn"?"ಭಾಗ":"Part"} {Math.min(narrationChunk+1,allChunks.length)} {visibleLanguage==="hi"?"में से":visibleLanguage==="kn"?"ರಲ್ಲಿ":"of"} {allChunks.length}</p>}
            {!('speechSynthesis' in window)&&<p role="status" className="mt-3 text-xs text-amber-200">{ui.narrationUnavailable}</p>}
          </header>
          <div ref={summaryScrollRef} className="min-h-0 flex-1 overflow-y-auto px-5 sm:px-6">
            <p className="border-b border-slate-800 py-4 text-sm leading-6 text-slate-300">{ui.guide}</p>
            {displaySections.map((section,index)=><section key={section.id} className="border-b border-slate-800 py-4 last:border-0" aria-labelledby={`section-${section.id}`}><div className="flex items-baseline gap-2"><span className="text-[11px] font-semibold text-teal-300">{index+1}.</span><h3 id={`section-${section.id}`} className="text-sm font-semibold text-white">{localizedTitle(section.id, section.title)}</h3></div>{section.intro&&<p className="mt-2 text-xs leading-5 text-amber-200">{section.intro}</p>}
              <div className="mt-2 space-y-2.5">{section.items.map(item=><article key={item.id} data-source-ids={item.sources.map(s=>s.id).join(" ")} className={`rounded-md transition-colors ${item.sources.some(s=>s.id===selectedId)?"bg-teal-950/40 -mx-2 px-2 py-1.5 ring-1 ring-teal-800/70":""}`}><p className={`text-sm leading-6 ${item.review?"text-amber-100":"text-slate-300"}`}>{item.review&&<span className="mr-1.5 rounded border border-amber-800 bg-amber-950/40 px-1.5 py-0.5 align-middle text-[9px] font-semibold uppercase tracking-wide text-amber-200">{ui.review}</span>}{item.text}</p>{item.translation_warning&&<p role="alert" className="mt-1 text-xs text-amber-300">{ui.warning}</p>}{item.sources.length>0&&<div className="mt-1 flex flex-wrap gap-x-2 gap-y-1">{item.sources.map((s,i)=><button key={`${s.id}-${i}`} type="button" onClick={()=>goToSource(s.id,s.page)} className="text-[11px] font-medium text-teal-300 underline decoration-teal-800 underline-offset-2 hover:text-teal-100">{item.sources.length>1?(i===0?ui.first:ui.second):ui.source} · {ui.page} {s.page}</button>)}</div>}{item.evidence&&<details className="mt-1"><summary className="cursor-pointer text-[10px] text-slate-500">{ui.sourceStatements}</summary><div className="mt-1.5 space-y-1.5">{item.evidence.map((text,i)=><p key={i} className="border-l border-slate-700 pl-2 text-[11px] leading-5 text-slate-400">{text}</p>)}</div></details>}</article>)}</div>
            </section>)}
            {displaySections.length===0&&translationStatus==="loading"&&<p role="status" className="py-8 text-sm text-slate-400">{ui.loading}</p>}{displaySections.length===0&&translationStatus!=="loading"&&<p className="py-8 text-sm text-slate-400">{ui.noData}</p>}
          </div>
          <footer className="border-t border-slate-700 bg-[#0b1923] px-5 py-3 text-[10px] leading-4 text-slate-500 sm:px-6">{ui.disclaimer} {narration!=="idle"&&(visibleLanguage==="hi"?"आवाज़ में सिर्फ़ यह सारांश पढ़ा जाता है, मूल कानूनी शर्तें नहीं।":visibleLanguage==="kn"?"ಧ್ವನಿ ಓದುವಿಕೆ ಈ ಸಾರಾಂಶವನ್ನು ಮಾತ್ರ ಓದುತ್ತದೆ; ಮೂಲ ಕಾನೂನು ಷರತ್ತುಗಳನ್ನು ಓದುವುದಿಲ್ಲ.":"Narration reads this summary only; it does not read the original legal clauses.")}</footer>
        </section>
      </div>:<section id="graphs-panel" role="tabpanel" aria-labelledby="graphs-tab" className="mx-auto max-w-[1500px] space-y-6">
        <header><h2 className="text-lg font-semibold text-white">{ui.graphsTitle}</h2><p className="mt-1 text-sm text-slate-400">{ui.graphsDesc}</p></header>
        <Suspense fallback={<p role="status" className="rounded-xl border border-slate-700 bg-[#0c1b25] p-5 text-sm text-slate-400">{ui.chartLoading}</p>}><FinancialCharts charts={data.charts} language={visibleLanguage} onSelectClauseId={goToSource}/></Suspense>
        <section className="rounded-2xl border border-slate-700 bg-[#0c1b25] p-5 sm:p-6" aria-labelledby="comparison-heading">
          <h3 id="comparison-heading" className="text-base font-semibold text-white">{ui.compare}</h3>
          {comparisonItems.length===0?<p className="mt-3 text-sm leading-6 text-slate-400">{ui.noCompare}</p>:<div className="mt-3 divide-y divide-slate-800">{comparisonItems.map(item=><article key={item.id} className="py-4 first:pt-1 last:pb-1"><p className="text-sm leading-6 text-amber-100"><span className="mr-2 rounded border border-amber-800 bg-amber-950/40 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-amber-200">{ui.review}</span>{item.text}</p><div className="mt-2 flex flex-wrap gap-2">{item.sources.map((s,i)=><button key={s.id} type="button" onClick={()=>goToSource(s.id,s.page)} className="text-xs font-medium text-teal-300 underline decoration-teal-800 underline-offset-2 hover:text-teal-100">{i===0?ui.first:ui.second} · {ui.page} {s.page}</button>)}</div></article>)}</div>}
        </section>
      </section>}
    </main>
  </div>;
};

export default AnalysisDashboard;
