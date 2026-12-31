import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, AlertCircle } from "lucide-react";
import { api, formatCompact, formatMoney } from "../api/client";
import { EChartBox } from "../components/charts/EChartBox";

interface CustomerStoryPageProps {
  partnerId: number;
  reportingCurrency: string;
  onBack: () => void;
  onOpenProduct: (productId: number) => void;
}

export function CustomerStoryPage({
  partnerId,
  reportingCurrency,
  onBack,
  onOpenProduct,
}: CustomerStoryPageProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["customer-story", partnerId, reportingCurrency],
    queryFn: () => api.customerStory(partnerId, reportingCurrency),
  });

  if (isLoading) return <div className="p-8 text-sm text-slate-500">Loading Customer Story...</div>;
  if (error || !data) {
    return (
      <div className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error instanceof Error ? error.message : "Customer not found"}
      </div>
    );
  }

  const cur = data.reporting_currency;
  const stale = data.days_since_last_order !== null && data.days_since_last_order > 60;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <button
            onClick={onBack}
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline mb-1"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Sales Overview
          </button>
          <h1 className="text-xl font-semibold text-slate-900">{data.summary.customer_name}</h1>
          <p className="text-xs text-slate-500">
            Country: {data.summary.country_code || "—"} · Last order:{" "}
            {data.summary.last_order_date ?? "—"}
          </p>
        </div>
        {stale && (
          <div className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 text-amber-800 px-3 py-1 text-xs font-medium">
            <AlertCircle className="w-3.5 h-3.5" />
            {data.days_since_last_order} days since last order
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Confirmed Order Value</p>
          <p className="text-xl font-bold mt-1">{formatMoney(data.summary.confirmed_order_value, cur)}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Invoiced Sales</p>
          <p className="text-xl font-bold mt-1">{formatMoney(data.summary.invoiced_sales, cur)}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Confirmed Orders</p>
          <p className="text-xl font-bold mt-1">{data.summary.order_count}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Avg Order Value</p>
          <p className="text-xl font-bold mt-1">{formatMoney(data.summary.avg_order_value, cur)}</p>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <h2 className="text-sm font-semibold text-slate-800 mb-3">Monthly Order Trend</h2>
        <EChartBox
          height={240}
          option={{
            tooltip: { trigger: "axis" },
            grid: { left: 56, right: 20, top: 16, bottom: 28 },
            xAxis: { type: "category", data: data.monthly_trend.map((d) => d.month) },
            yAxis: {
              type: "value",
              axisLabel: { formatter: (v: number) => formatCompact(v) },
            },
            series: [
              {
                name: "Order Value",
                type: "bar",
                itemStyle: { color: "#4f46e5", borderRadius: [4, 4, 0, 0] },
                data: data.monthly_trend.map((d) => d.confirmed_order_value),
              },
            ],
          }}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Top Products Purchased</h2>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 border-b border-slate-100">
                <th className="py-2">Product</th>
                <th className="py-2 text-right">Qty</th>
                <th className="py-2 text-right">Value</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {data.top_products.map((p) => (
                <tr
                  key={p.product_id}
                  onClick={() => onOpenProduct(p.product_id)}
                  className="hover:bg-indigo-50/60 cursor-pointer"
                >
                  <td className="py-2 text-indigo-700 font-medium">{p.product_name}</td>
                  <td className="py-2 text-right">{p.qty_ordered.toLocaleString("en-GB")}</td>
                  <td className="py-2 text-right font-medium">
                    {formatMoney(p.confirmed_order_value, cur)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Recent Order Lines</h2>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-slate-500 border-b border-slate-100">
                <th className="py-2">Order</th>
                <th className="py-2">Date</th>
                <th className="py-2">State</th>
                <th className="py-2 text-right">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {data.recent_lines.map((l) => (
                <tr key={l.sale_line_id}>
                  <td className="py-2 font-medium">{l.order_name}</td>
                  <td className="py-2 text-slate-600">{l.order_date}</td>
                  <td className="py-2 capitalize text-slate-600">{l.order_state}</td>
                  <td className="py-2 text-right font-medium">{formatMoney(l.amount, cur)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
