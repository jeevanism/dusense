import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, TrendingDown, TrendingUp } from "lucide-react";
import { api, formatCompact, formatMoney } from "../api/client";
import type { SalesFiltersState } from "../api/types";
import { EChartBox } from "../components/charts/EChartBox";

interface SalesDashboardPageProps {
  filters: SalesFiltersState;
  onOpenCustomer: (partnerId: number) => void;
  onOpenProduct: (productId: number) => void;
}

export function SalesDashboardPage({
  filters,
  onOpenCustomer,
  onOpenProduct,
}: SalesDashboardPageProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["sales-overview", filters],
    queryFn: () => api.salesOverview(filters),
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-slate-500">Loading Sales overview from DuckDB...</div>;
  }
  if (error || !data) {
    return (
      <div className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error instanceof Error ? error.message : "Failed to load overview"}
      </div>
    );
  }

  const cur = data.reporting_currency;
  const delta = data.previous_period_delta_pct;

  const cards = [
    {
      label: "Confirmed Order Value",
      value: formatMoney(data.kpis.confirmed_order_value, cur),
      sub:
        delta !== null ? (
          <span
            className={`inline-flex items-center gap-1 text-xs font-medium ${delta >= 0 ? "text-emerald-600" : "text-rose-600"}`}
          >
            {delta >= 0 ? <TrendingUp className="w-3.5 h-3.5" /> : <TrendingDown className="w-3.5 h-3.5" />}
            {delta >= 0 ? "+" : ""}
            {delta}% vs prev period
          </span>
        ) : (
          <span className="text-xs text-slate-400">Untaxed, excl. draft/cancel</span>
        ),
    },
    {
      label: "Delivered Value",
      value: formatMoney(data.kpis.delivered_value, cur),
      sub: <span className="text-xs text-slate-400">Qty-delivered basis</span>,
    },
    {
      label: "Invoiced Sales",
      value: formatMoney(data.kpis.invoiced_sales, cur),
      sub: <span className="text-xs text-slate-400">Order-line invoiced basis</span>,
    },
    {
      label: "Confirmed Orders",
      value: data.kpis.order_count.toLocaleString("en-GB"),
      sub: (
        <span className="text-xs text-slate-400">
          {data.kpis.cancelled_orders.toLocaleString("en-GB")} cancelled
        </span>
      ),
    },
    {
      label: "Avg Order Value",
      value: formatMoney(data.kpis.avg_order_value, cur),
      sub: <span className="text-xs text-slate-400">Per distinct order</span>,
    },
    {
      label: "Active Customers",
      value: data.kpis.active_customers.toLocaleString("en-GB"),
      sub: <span className="text-xs text-slate-400">Distinct ordering partners</span>,
    },
  ];

  if (data.show_margin && data.kpis.estimated_margin !== null) {
    cards.push({
      label: "Estimated Margin",
      value: formatMoney(data.kpis.estimated_margin, cur),
      sub: <span className="text-xs text-indigo-600">cost:read enabled</span>,
    });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Sales Executive Overview</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Snapshot <code className="text-slate-700">{data.snapshot_id}</code> · Query executed in{" "}
            <span className="font-medium text-emerald-700">{data.execution_ms} ms</span> · Currency:{" "}
            <span className="font-medium">{cur === "COMPANY_NATIVE" ? "Company Native" : cur}</span>
          </p>
        </div>
      </div>

      {data.kpis.missing_fx_rates > 0 && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            {data.kpis.missing_fx_rates.toLocaleString("en-GB")} row(s) lacked an effective FX rate
            for {cur}. Check <code>res_currency_rate</code> in Odoo 20.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <p className="text-xs font-medium text-slate-500">{c.label}</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{c.value}</p>
            <div className="mt-1.5">{c.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">
            Monthly Confirmed Order Value vs. Invoiced Sales
          </h2>
          <EChartBox
            option={{
              tooltip: { trigger: "axis" },
              legend: { bottom: 0, textStyle: { fontSize: 11 } },
              grid: { left: 56, right: 20, top: 18, bottom: 42 },
              xAxis: {
                type: "category",
                data: data.monthly_trend.map((d) => d.month),
                axisLabel: { fontSize: 10 },
              },
              yAxis: {
                type: "value",
                axisLabel: { fontSize: 10, formatter: (v: number) => formatCompact(v) },
              },
              series: [
                {
                  name: "Confirmed Order Value",
                  type: "line",
                  smooth: true,
                  areaStyle: { opacity: 0.14 },
                  itemStyle: { color: "#4f46e5" },
                  data: data.monthly_trend.map((d) => d.confirmed_order_value),
                },
                {
                  name: "Invoiced Sales",
                  type: "line",
                  smooth: true,
                  itemStyle: { color: "#10b981" },
                  data: data.monthly_trend.map((d) => d.invoiced_sales),
                },
              ],
            }}
          />
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Sales Channel Mix</h2>
          <EChartBox
            option={{
              tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
              grid: { left: 110, right: 20, top: 10, bottom: 26 },
              xAxis: {
                type: "value",
                axisLabel: { fontSize: 10, formatter: (v: number) => formatCompact(v) },
              },
              yAxis: {
                type: "category",
                inverse: true,
                data: data.by_channel.map((c) => c.team_name),
                axisLabel: { fontSize: 11 },
              },
              series: [
                {
                  type: "bar",
                  barWidth: 18,
                  itemStyle: { color: "#6366f1", borderRadius: [0, 6, 6, 0] },
                  data: data.by_channel.map((c) => c.confirmed_order_value),
                },
              ],
            }}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-1">Top 10 Customers</h2>
          <p className="text-xs text-slate-400 mb-3">Click any customer to open Customer Story</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500 border-b border-slate-100">
                  <th className="py-2 font-medium">Customer</th>
                  <th className="py-2 font-medium">Orders</th>
                  <th className="py-2 font-medium text-right">Order Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {data.top_customers.map((c) => (
                  <tr
                    key={c.partner_id}
                    onClick={() => onOpenCustomer(c.partner_id)}
                    className="hover:bg-indigo-50/60 cursor-pointer transition"
                  >
                    <td className="py-2 font-medium text-indigo-700">{c.customer_name}</td>
                    <td className="py-2 text-slate-600">{c.order_count}</td>
                    <td className="py-2 text-right font-medium text-slate-900">
                      {formatMoney(c.confirmed_order_value, cur)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-1">Top 10 Products</h2>
          <p className="text-xs text-slate-400 mb-3">Click any product to open Product Story</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500 border-b border-slate-100">
                  <th className="py-2 font-medium">Product</th>
                  <th className="py-2 font-medium">Category</th>
                  <th className="py-2 font-medium text-right">Order Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {data.top_products.map((p) => (
                  <tr
                    key={p.product_id}
                    onClick={() => onOpenProduct(p.product_id)}
                    className="hover:bg-indigo-50/60 cursor-pointer transition"
                  >
                    <td className="py-2 font-medium text-indigo-700">
                      {p.product_name}{" "}
                      <span className="text-xs text-slate-400 font-normal">{p.sku}</span>
                    </td>
                    <td className="py-2 text-slate-600 text-xs">{p.category_name}</td>
                    <td className="py-2 text-right font-medium text-slate-900">
                      {formatMoney(p.confirmed_order_value, cur)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
