import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Link2 } from "lucide-react";
import { api, formatMoney } from "../api/client";

interface MoDetailPageProps {
  productionId: number;
  reportingCurrency: string;
  onBack: () => void;
  onOpenCustomer: (partnerId: number) => void;
}

export function MoDetailPage({
  productionId,
  reportingCurrency,
  onBack,
  onOpenCustomer,
}: MoDetailPageProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ["mo-detail", productionId, reportingCurrency],
    queryFn: () => api.moDetail(productionId, reportingCurrency),
  });

  if (isLoading) return <div className="p-8 text-sm text-slate-500">Loading Manufacturing Order...</div>;
  if (error || !data) {
    return (
      <div className="m-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
        {error instanceof Error ? error.message : "MO not found"}
      </div>
    );
  }

  const o = data.order;
  const cur = data.reporting_currency;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <button
            onClick={onBack}
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline mb-1"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Manufacturing Overview
          </button>
          <h1 className="text-xl font-semibold text-slate-900">
            {o.mo_name} — <span className="font-normal text-slate-600">{o.product_name}</span>
          </h1>
          <p className="text-xs text-slate-500">
            {o.company_name} · {o.category_name} · State: <span className="capitalize">{o.state}</span> ·
            Start: {o.start_date} · Deadline: {o.deadline_date ?? "—"}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {o.is_outdated_bom && (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 text-amber-800 px-3 py-1 text-xs font-medium">
              <AlertTriangle className="w-3.5 h-3.5" /> Outdated BoM
            </span>
          )}
          {data.linked_sale && (
            <button
              onClick={() => onOpenCustomer(data.linked_sale!.partner_id)}
              className="inline-flex items-center gap-1 rounded-full bg-indigo-100 text-indigo-700 px-3 py-1 text-xs font-medium hover:bg-indigo-200"
            >
              <Link2 className="w-3.5 h-3.5" /> {data.linked_sale.order_name} ({data.linked_sale.customer_name})
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Produced / Planned</p>
          <p className="text-xl font-bold mt-1">
            {o.qty_produced} / {o.qty_planned}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Duration (Real / Exp)</p>
          <p className="text-xl font-bold mt-1">
            {o.duration_real_min} / {o.duration_expected_min} min
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">Scrap Qty</p>
          <p className="text-xl font-bold text-rose-600 mt-1">{o.scrap_qty}</p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <p className="text-xs text-slate-500">On-Time</p>
          <p className="text-xl font-bold mt-1">
            {o.is_on_time === null ? "—" : o.is_on_time ? "Yes" : "Delayed"}
          </p>
        </div>
      </div>

      {data.show_costs && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-indigo-50/60 rounded-xl border border-indigo-200 p-4">
            <p className="text-xs text-indigo-700">Material Cost</p>
            <p className="text-lg font-bold mt-1">{formatMoney(o.component_cost, cur)}</p>
          </div>
          <div className="bg-indigo-50/60 rounded-xl border border-indigo-200 p-4">
            <p className="text-xs text-indigo-700">Work Order Cost</p>
            <p className="text-lg font-bold mt-1">{formatMoney(o.wo_cost, cur)}</p>
          </div>
          <div className="bg-rose-50/60 rounded-xl border border-rose-200 p-4">
            <p className="text-xs text-rose-700">Scrap Value</p>
            <p className="text-lg font-bold mt-1">{formatMoney(o.scrap_value, cur)}</p>
          </div>
          <div className="bg-indigo-50/60 rounded-xl border border-indigo-200 p-4">
            <p className="text-xs text-indigo-700">Extra Cost</p>
            <p className="text-lg font-bold mt-1">{formatMoney(o.extra_cost, cur)}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Component &amp; Scrap Moves</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-100">
                  <th className="py-2">Component</th>
                  <th className="py-2">Kind</th>
                  <th className="py-2 text-right">Qty</th>
                  {data.show_costs && <th className="py-2 text-right">Value</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {data.moves.map((m) => (
                  <tr key={m.move_id} className={m.is_scrap ? "bg-rose-50/40" : ""}>
                    <td className="py-2 font-medium text-slate-800">
                      {m.product_name}
                      {m.scrap_reasons && (
                        <div className="text-[10px] text-rose-600">{m.scrap_reasons}</div>
                      )}
                    </td>
                    <td className="py-2 text-slate-600">{m.move_kind}</td>
                    <td className="py-2 text-right">{m.qty_done}</td>
                    {data.show_costs && (
                      <td className="py-2 text-right">{formatMoney(m.move_value_company, cur)}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Work Orders</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-100">
                  <th className="py-2">Operation</th>
                  <th className="py-2">Work Center</th>
                  <th className="py-2 text-right">Real / Exp (min)</th>
                  {data.show_costs && <th className="py-2 text-right">Cost</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-50">
                {data.workorders.map((w) => (
                  <tr key={w.workorder_id}>
                    <td className="py-2 font-medium">{w.operation_name}</td>
                    <td className="py-2 text-slate-600">{w.workcenter_name}</td>
                    <td className="py-2 text-right">
                      {w.duration_real_min} / {w.duration_expected_min}
                    </td>
                    {data.show_costs && (
                      <td className="py-2 text-right">{formatMoney(w.workorder_cost_company, cur)}</td>
                    )}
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
