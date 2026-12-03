import React from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartData } from "../types/analysis";

interface FinancialChartsProps {
  charts: ChartData;
  onSelectClauseId?: (clauseId: string, pageNumber: number) => void;
}

export const FinancialCharts: React.FC<FinancialChartsProps> = ({ charts, onSelectClauseId }) => {
  const hasMonetary = charts.monetary_charges.length > 0;
  const hasRates = charts.percentage_rates.length > 0;

  if (!hasMonetary && !hasRates) {
    return (
      <div className="bg-[#0c1b25] border border-slate-700 rounded-xl p-6 text-sm text-slate-400">
        No structured charges or percentage rates were available for a reliable financial chart.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {hasMonetary && (
          <div className="bg-[#0c1b25] border border-slate-700 rounded-xl p-5">
            <div className="mb-4">
              <h3 className="text-sm font-semibold text-slate-100">Extracted Monetary Charges</h3>
              <p className="text-xs text-slate-400">
                Distinct rupee charges and instalments found in the agreement
              </p>
            </div>
            <div className="w-full" style={{ height: Math.max(220, charts.monetary_charges.length * 42 + 40) }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={charts.monetary_charges}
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
                      "Extracted Amount",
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
              <h3 className="text-sm font-semibold text-slate-100">Extracted Rates &amp; Percentage Charges</h3>
              <p className="text-xs text-slate-400">
                Interest rates, fee percentages, and penalty rates as stated
              </p>
            </div>
            <div className="w-full" style={{ height: Math.max(220, charts.percentage_rates.length * 42 + 40) }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={charts.percentage_rates}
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
                      "Extracted Rate",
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
