import React from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartData } from "../types/analysis";

interface FinancialChartsProps {
  charts: ChartData;
  language?: "en" | "hi" | "kn";
  onSelectClauseId?: (clauseId: string, pageNumber: number) => void;
}

const chartText = {
  en: { none:"No structured charges or percentage rates were available for a reliable financial chart.", amount:"Extracted Monetary Charges", amountDesc:"Distinct rupee charges and instalments found in the agreement", extractedAmount:"Extracted Amount", rates:"Extracted Rates & Percentage Charges", ratesDesc:"Interest rates, fee percentages, and penalty rates as stated", extractedRate:"Extracted Rate" },
  hi: { none:"विश्वसनीय वित्तीय चार्ट के लिए शुल्क या प्रतिशत दरों की संरचित जानकारी उपलब्ध नहीं थी।", amount:"निकाले गए मौद्रिक शुल्क", amountDesc:"समझौते में मिली अलग-अलग रुपये की फीस और किस्तें", extractedAmount:"निकाली गई राशि", rates:"निकाली गई दरें और प्रतिशत शुल्क", ratesDesc:"दस्तावेज़ में दी गई ब्याज दरें, फीस के प्रतिशत और दंड दरें", extractedRate:"निकाली गई दर" },
  kn: { none:"ವಿಶ್ವಾಸಾರ್ಹ ಹಣಕಾಸಿನ ಚಾರ್ಟ್‌ಗೆ ಬೇಕಾದ ಶುಲ್ಕ ಅಥವಾ ಶೇಕಡಾವಾರು ದರಗಳ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ.", amount:"ತೆಗೆದ ಹಣಕಾಸಿನ ಶುಲ್ಕಗಳು", amountDesc:"ಒಪ್ಪಂದದಲ್ಲಿ ಕಂಡುಬಂದ ಪ್ರತ್ಯೇಕ ರೂಪಾಯಿ ಶುಲ್ಕಗಳು ಮತ್ತು ಕಂತುಗಳು", extractedAmount:"ತೆಗೆದ ಮೊತ್ತ", rates:"ತೆಗೆದ ದರಗಳು ಮತ್ತು ಶೇಕಡಾವಾರು ಶುಲ್ಕಗಳು", ratesDesc:"ದಾಖಲೆಯಲ್ಲಿರುವ ಬಡ್ಡಿ ದರಗಳು, ಶುಲ್ಕದ ಶೇಕಡಾವಾರು ಮತ್ತು ದಂಡದ ದರಗಳು", extractedRate:"ತೆಗೆದ ದರ" },
} as const;
const chargeNames = {
  hi: { PROCESSING_FEE:"प्रोसेसिंग फीस", PENALTY:"देर से भुगतान का जुर्माना", FORECLOSURE_CHARGE:"लोन बंद करने का शुल्क", PREPAYMENT_CHARGE:"पहले भुगतान का शुल्क", OTHER_FINANCIAL_AMOUNT:"अन्य राशि", EMI:"मासिक किस्त (EMI)", TAX:"टैक्स / GST", PREMIUM:"बीमा प्रीमियम", INTEREST_RATE:"ब्याज दर", OTHER_PERCENTAGE:"प्रतिशत दर" },
  kn: { PROCESSING_FEE:"ಪ್ರೊಸೆಸಿಂಗ್ ಶುಲ್ಕ", PENALTY:"ತಡ ಪಾವತಿ ದಂಡ", FORECLOSURE_CHARGE:"ಸಾಲ ಮುಚ್ಚುವ ಶುಲ್ಕ", PREPAYMENT_CHARGE:"ಮುಂಗಡ ಪಾವತಿ ಶುಲ್ಕ", OTHER_FINANCIAL_AMOUNT:"ಇತರೆ ಮೊತ್ತ", EMI:"ತಿಂಗಳ ಕಂತು (EMI)", TAX:"ತೆರಿಗೆ / GST", PREMIUM:"ವಿಮೆ ಪ್ರೀಮಿಯಂ", INTEREST_RATE:"ಬಡ್ಡಿ ದರ", OTHER_PERCENTAGE:"ಶೇಕಡಾವಾರು ದರ" },
} as const;

export const FinancialCharts: React.FC<FinancialChartsProps> = ({ charts, language = "en", onSelectClauseId }) => {
  const t = chartText[language];
  const localizedLabel = (label: string, entity: string, short = false) => {
    if (language === "en") return label;
    const name = chargeNames[language][entity as keyof typeof chargeNames[typeof language]];
    if (!name) return label;
    const period = label.match(/(?: \/ mo| p\.a\.| \/ day)$/)?.[0] || "";
    return short ? `${name}${period}` : `${name}${label.match(/ \(p\.\d+\)/)?.[0] || ""}${period}`;
  };
  const monetaryData = charts.monetary_charges.map(point => ({ ...point, label: localizedLabel(point.label, point.entity_label), short_label: localizedLabel(point.short_label, point.entity_label, true) }));
  const rateData = charts.percentage_rates.map(point => ({ ...point, label: localizedLabel(point.label, point.entity_label), short_label: localizedLabel(point.short_label, point.entity_label, true) }));
  const hasMonetary = charts.monetary_charges.length > 0;
  const hasRates = charts.percentage_rates.length > 0;

  if (!hasMonetary && !hasRates) {
    return (
      <div className="bg-[#0c1b25] border border-slate-700 rounded-xl p-6 text-sm text-slate-400">
        {t.none}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {hasMonetary && (
          <div className="bg-[#0c1b25] border border-slate-700 rounded-xl p-5">
            <div className="mb-4">
              <h3 className="text-sm font-semibold text-slate-100">{t.amount}</h3>
              <p className="text-xs text-slate-400">
                {t.amountDesc}
              </p>
            </div>
            <div className="w-full" style={{ height: Math.max(220, monetaryData.length * 42 + 40) }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={monetaryData}
                  layout="vertical"
                  margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#30434d" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 11, fill: "#aabac0" }} />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={170}
                    tick={{ fontSize: 11, fill: "#d5e0e4" }}
                  />
                  <Tooltip
                    formatter={(_val: number, _name: string, props: { payload?: { formatted?: string } }) => [
                      props.payload?.formatted || String(_val),
                      t.extractedAmount,
                    ]}
                    contentStyle={{ borderRadius: "8px", borderColor: "#30434d", backgroundColor: "#12242f", color: "#e4ecef", fontSize: "12px" }}
                  />
                  <Bar
                    dataKey="amount"
                    fill="#628d99"
                    radius={[0, 4, 4, 0]}
                    barSize={18}
                    className={onSelectClauseId ? "cursor-pointer" : ""}
                    onClick={(data) => {
                      if (onSelectClauseId && data?.clause_id) {
                        onSelectClauseId(data.clause_id, data.page_number || 1);
                      }
                    }}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {hasRates && (
          <div className="bg-[#0c1b25] border border-slate-700 rounded-xl p-5">
            <div className="mb-4">
              <h3 className="text-sm font-semibold text-slate-100">{t.rates}</h3>
              <p className="text-xs text-slate-400">
                {t.ratesDesc}
              </p>
            </div>
            <div className="w-full" style={{ height: Math.max(220, rateData.length * 42 + 40) }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={rateData}
                  layout="vertical"
                  margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#30434d" horizontal={false} />
                  <XAxis type="number" unit="%" tick={{ fontSize: 11, fill: "#aabac0" }} />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={175}
                    tick={{ fontSize: 11, fill: "#d5e0e4" }}
                  />
                  <Tooltip
                    formatter={(_val: number, _name: string, props: { payload?: { formatted?: string } }) => [
                      props.payload?.formatted || `${_val}%`,
                      t.extractedRate,
                    ]}
                    contentStyle={{ borderRadius: "8px", borderColor: "#30434d", backgroundColor: "#12242f", color: "#e4ecef", fontSize: "12px" }}
                  />
                  <Bar
                    dataKey="rate"
                    fill="#55a59a"
                    radius={[0, 4, 4, 0]}
                    barSize={18}
                    className={onSelectClauseId ? "cursor-pointer" : ""}
                    onClick={(data) => {
                      if (onSelectClauseId && data?.clause_id) {
                        onSelectClauseId(data.clause_id, data.page_number || 1);
                      }
                    }}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
