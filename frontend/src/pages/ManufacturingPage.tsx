import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Factory, Link2 } from "lucide-react";
import { api, formatCompact, formatMoney } from "../api/client";
import type { SalesFiltersState } from "../api/types";
import { EChartBox } from "../components/charts/EChartBox";

interface ManufacturingPageProps {
  filters: SalesFiltersState;
  onOpenMo: (productionId: number) => void;
}

export function ManufacturingPage({ filters, onOpenMo }: ManufacturingPageProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["mrp-overview", filters],
    queryFn: () => api.mrpOverview(filters),
  });

  if (isLoading) {
    return <div className="p-8 text-sm text-slate-500">Loading Manufacturing overview from DuckDB...</div>;
  }
  if (error || !data) {
    return (
      <div className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error instanceof Error ? error.message : "Failed to load manufacturing overview"}
      </div>
    );
  }

  const cur = data.reporting_currency;
  const k = data.kpis;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 flex items-center gap-2">
            <Factory className="w-5 h-5 text-indigo-600" /> Manufacturing Operations Overview
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Snapshot <code className="text-slate-700">{data.snapshot_id}</code> · Query executed in{" "}
            <span className="font-medium text-emerald-700">{data.execution_ms} ms</span> ·{" "}
            {data.show_costs ? "Core + Advanced Costing" : "Core MRP (cost:read hidden)"}
          </p>
        </div>
      </div>

      {k.missing_fx_rates > 0 && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            {k.missing_fx_rates.toLocaleString("en-GB")} MO row(s) lacked an effective FX rate for{" "}
            {cur}.
          </span>
        </div>
      )}

      {/* Core MRP KPIs (0.3a) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Manufacturing Orders</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{k.mo_count.toLocaleString("en-GB")}</p>
          <p className="text-xs text-slate-400 mt-1 inline-flex items-center gap-1">
            <Link2 className="w-3 h-3" /> {k.linked_to_sale_count.toLocaleString("en-GB")} linked to SO
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Units Produced</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">
            {k.qty_produced.toLocaleString("en-GB", { maximumFractionDigits: 0 })}
          </p>
          <p className="text-xs text-slate-400 mt-1">
            of {k.qty_planned.toLocaleString("en-GB", { maximumFractionDigits: 0 })} planned
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">On-Time Completion</p>
          <p className="text-2xl font-bold text-emerald-700 mt-1">{k.on_time_rate_pct.toFixed(1)}%</p>
          <p className="text-xs text-slate-400 mt-1">Completed ≤ deadline</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Scrap Quantity</p>
          <p className="text-2xl font-bold text-rose-600 mt-1">
            {k.scrap_qty.toLocaleString("en-GB", { maximumFractionDigits: 0 })}
          </p>
          <p className="text-xs text-slate-400 mt-1">From stock_move.is_scrap</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">Outdated BoM MOs</p>
          <p className="text-2xl font-bold text-amber-600 mt-1">
            {k.outdated_bom_count.toLocaleString("en-GB")}
          </p>
          <p className="text-xs text-slate-400 mt-1">is_outdated_bom flag</p>
        </div>
      </div>

      {/* Advanced Costing Strip (0.3b — gated by cost:read) */}
      {data.show_costs && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-indigo-50/60 rounded-xl border border-indigo-200 p-4">
            <p className="text-xs font-medium text-indigo-700">Material Cost (stock_move.value)</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{formatMoney(k.component_cost, cur)}</p>
          </div>
          <div className="bg-indigo-50/60 rounded-xl border border-indigo-200 p-4">
            <p className="text-xs font-medium text-indigo-700">Work Order Cost</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{formatMoney(k.wo_cost, cur)}</p>
          </div>
          <div className="bg-rose-50/60 rounded-xl border border-rose-200 p-4">
            <p className="text-xs font-medium text-rose-700">Scrap Value</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{formatMoney(k.scrap_value, cur)}</p>
          </div>
          <div className="bg-indigo-50/60 rounded-xl border border-indigo-200 p-4">
            <p className="text-xs font-medium text-indigo-700">Est. Unit Mfg Cost</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{formatMoney(k.unit_mfg_cost, cur)}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Monthly Units Produced vs. Scrap</h2>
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
                  name: "Produced",
                  type: "bar",
                  itemStyle: { color: "#4f46e5", borderRadius: [3, 3, 0, 0] },
                  data: data.monthly_trend.map((d) => d.qty_produced),
                },
                {
                  name: "Scrap",
                  type: "line",
                  smooth: true,
                  itemStyle: { color: "#e11d48" },
                  data: data.monthly_trend.map((d) => d.scrap_qty),
                },
              ],
            }}
          />
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">MO Status Breakdown</h2>
          <EChartBox
            option={{
              tooltip: { trigger: "item" },
              series: [
                {
                  type: "pie",
                  radius: ["45%", "72%"],
                  label: { formatter: "{b}: {d}%", fontSize: 11 },
                  data: data.by_state.map((s) => ({ name: s.state, value: s.mo_count })),
                },
              ],
            }}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">
            Work Center Duration: Expected vs. Real (min)
          </h2>
          <EChartBox
            height={250}
            option={{
              tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
              legend: { bottom: 0, textStyle: { fontSize: 11 } },
              grid: { left: 130, right: 20, top: 10, bottom: 38 },
              xAxis: { type: "value", axisLabel: { formatter: (v: number) => formatCompact(v) } },
              yAxis: {
                type: "category",
                inverse: true,
                data: data.workcenter_load.map((w) => w.workcenter_name ?? "Unassigned"),
                axisLabel: { fontSize: 11 },
              },
              series: [
                {
                  name: "Expected",
                  type: "bar",
                  itemStyle: { color: "#94a3b8" },
                  data: data.workcenter_load.map((w) => w.expected_min),
                },
                {
                  name: "Real",
                  type: "bar",
                  itemStyle: { color: "#4f46e5" },
                  data: data.workcenter_load.map((w) => w.real_min),
                },
              ],
            }}
          />
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Top Scrap Reasons</h2>
          <EChartBox
            height={250}
            option={{
              tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
              grid: { left: 130, right: 20, top: 10, bottom: 26 },
              xAxis: { type: "value", axisLabel: { formatter: (v: number) => formatCompact(v) } },
              yAxis: {
                type: "category",
                inverse: true,
                data: data.scrap_by_reason.map((r) => r.reason),
                axisLabel: { fontSize: 11 },
              },
              series: [
                {
                  type: "bar",
                  barWidth: 18,
                  itemStyle: { color: "#e11d48", borderRadius: [0, 6, 6, 0] },
                  data: data.scrap_by_reason.map((r) => r.scrap_qty),
                },
              ],
            }}
          />
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-800 mb-1">Recent Manufacturing Orders</h2>
        <p className="text-xs text-slate-400 mb-3">Click any MO to inspect component moves, scrap &amp; work orders</p>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-slate-500 border-b border-slate-100">
                <th className="py-2">MO</th>
                <th className="py-2">Product</th>
                <th className="py-2">Start</th>
                <th className="py-2">State</th>
                <th className="py-2 text-right">Produced / Planned</th>
                <th className="py-2 text-right">Scrap</th>
                <th className="py-2 text-center">Flags</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {data.recent_orders.map((m) => (
                <tr
                  key={m.production_id}
                  onClick={() => onOpenMo(m.production_id)}
                  className="hover:bg-indigo-50/60 cursor-pointer"
                >
                  <td className="py-2 font-medium text-indigo-700">{m.mo_name}</td>
                  <td className="py-2 text-slate-700">{m.product_name}</td>
                  <td className="py-2 text-slate-500">{m.start_date}</td>
                  <td className="py-2 capitalize">{m.state}</td>
                  <td className="py-2 text-right">
                    {m.qty_produced} / {m.qty_planned}
                  </td>
                  <td className="py-2 text-right text-rose-600">{m.scrap_qty || "—"}</td>
                  <td className="py-2 text-center space-x-1">
                    {m.is_outdated_bom && (
                      <span className="rounded bg-amber-100 text-amber-800 px-1.5 py-0.5 text-[10px]">
                        Outdated BoM
                      </span>
                    )}
                    {m.sale_line_id !== null && (
                      <span className="rounded bg-indigo-100 text-indigo-700 px-1.5 py-0.5 text-[10px]">
                        SO
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
