import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { api, formatCompact, formatMoney } from "../api/client";
import { EChartBox } from "../components/charts/EChartBox";

interface ProductStoryPageProps {
  productId: number;
  reportingCurrency: string;
  onBack: () => void;
  onOpenCustomer: (partnerId: number) => void;
}

export function ProductStoryPage({
  productId,
  reportingCurrency,
  onBack,
  onOpenCustomer,
}: ProductStoryPageProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["product-story", productId, reportingCurrency],
    queryFn: () => api.productStory(productId, reportingCurrency),
  });

  if (isLoading) return <div className="p-8 text-sm text-slate-500">Loading Product Story...</div>;
  if (error || !data) {
    return (
      <div className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error instanceof Error ? error.message : "Product not found"}
      </div>
    );
  }

  const cur = data.reporting_currency;

  return (
    <div className="space-y-6">
      <div>
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline mb-1"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Sales Overview
        </button>
        <h1 className="text-xl font-semibold text-slate-900">
          {data.summary.product_name}{" "}
          <span className="text-sm text-slate-400 font-normal">{data.summary.sku}</span>
        </h1>
        <p className="text-xs text-slate-500">{data.summary.category_path}</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Confirmed Order Value</p>
          <p className="text-xl font-bold mt-1">{formatMoney(data.summary.confirmed_order_value, cur)}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Units Ordered</p>
          <p className="text-xl font-bold mt-1">{data.summary.qty_ordered.toLocaleString("en-GB")}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Orders</p>
          <p className="text-xl font-bold mt-1">{data.summary.order_count}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Buying Customers</p>
          <p className="text-xl font-bold mt-1">{data.summary.customer_count}</p>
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
                type: "line",
                smooth: true,
                areaStyle: { opacity: 0.14 },
                itemStyle: { color: "#0ea5e9" },
                data: data.monthly_trend.map((d) => d.confirmed_order_value),
              },
            ],
          }}
        />
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <h2 className="text-sm font-semibold text-slate-800 mb-3">Top Customers</h2>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 border-b border-slate-100">
              <th className="py-2">Customer</th>
              <th className="py-2">Country</th>
              <th className="py-2 text-right">Qty</th>
              <th className="py-2 text-right">Value</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {data.top_customers.map((c) => (
              <tr
                key={c.partner_id}
                onClick={() => onOpenCustomer(c.partner_id)}
                className="hover:bg-indigo-50/60 cursor-pointer"
              >
                <td className="py-2 text-indigo-700 font-medium">{c.customer_name}</td>
                <td className="py-2 text-slate-600">{c.country_code || "—"}</td>
                <td className="py-2 text-right">{c.qty_ordered.toLocaleString("en-GB")}</td>
                <td className="py-2 text-right font-medium">
                  {formatMoney(c.confirmed_order_value, cur)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
