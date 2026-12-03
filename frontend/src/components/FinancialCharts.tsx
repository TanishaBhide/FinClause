import React from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartData } from "../types/analysis";

interface FinancialChartsProps {
  charts: ChartData;
  onSelectClauseId?: (clauseId: string, pageNumber: number) => void;
}

export const FinancialCharts: React.FC<FinancialChartsProps> = ({ charts, onSelectClauseId }) => {
  const hasCategories = charts.category_distribution.length > 0;
  const hasMonetary = charts.monetary_charges.length > 0;
  const hasRates = charts.percentage_rates.length > 0;

  if (!hasCategories && !hasMonetary && !hasRates) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-600">
        No structured financial figures or category distributions were extracted from this document to chart.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {hasCategories && (
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-slate-900">Financial Clauses by Category</h3>
            <p className="text-xs text-slate-500">Counts of clauses identified across the uploaded document</p>
          </div>
          <div className="w-full" style={{ height: Math.max(220, charts.category_distribution.length * 40 + 40) }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={charts.category_distribution}
                layout="vertical"
                margin={{ top: 4, right: 24, left: 12, bottom: 4 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#30434d" horizontal={false} />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: "#aabac0" }} />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={190}
                  tick={{ fontSize: 12, fill: "#d5e0e4" }}
                />
                <Tooltip
                  formatter={(value: number) => [`${value} clause(s)`, "Count"]}
                  contentStyle={{ borderRadius: "8px", borderColor: "#30434d", backgroundColor: "#12242f", color: "#e4ecef", fontSize: "12px" }}
                />
              <Bar dataKey="count" fill="#438e89" radius={[0, 4, 4, 0]} barSize={20} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {hasMonetary && (
          <div className="bg-white border border-slate-200 rounded-xl p-5">
            <div className="mb-4">
              <h3 className="text-sm font-semibold text-slate-900">Extracted Monetary Charges (INR)</h3>
              <p className="text-xs text-slate-500">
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
          <div className="bg-white border border-slate-200 rounded-xl p-5">
            <div className="mb-4">
              <h3 className="text-sm font-semibold text-slate-900">Extracted Rates &amp; Percentage Charges</h3>
              <p className="text-xs text-slate-500">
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
