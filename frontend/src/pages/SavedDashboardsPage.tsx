import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LayoutGrid, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { SavedWidgetItem } from "../api/types";
import { DynamicWidgetChart } from "../components/charts/DynamicWidgetChart";

interface SavedDashboardsPageProps {
  reportingCurrency: string;
}

function SavedWidgetCard({
  widget,
  reportingCurrency,
  onDelete,
}: {
  widget: SavedWidgetItem;
  reportingCurrency: string;
  onDelete: (id: number) => void;
}) {
  const runQ = useQuery({
    queryKey: ["run-widget", widget.id, reportingCurrency],
    queryFn: () => api.runWidget(widget.id, reportingCurrency),
  });

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col">
      <div className="flex items-start justify-between gap-2 mb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{widget.title}</h3>
          <p className="text-[11px] text-slate-400 mt-0.5">
            {widget.spec.model} · {widget.chart_type}
            {runQ.data ? ` · ${runQ.data.execution_ms} ms` : ""}
          </p>
        </div>
        {widget.is_owner && (
          <button
            onClick={() => onDelete(widget.id)}
            className="text-slate-400 hover:text-rose-600 p-1"
            title="Remove pinned widget"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        )}
      </div>

      {runQ.isLoading && <div className="py-10 text-center text-xs text-slate-400">Running query...</div>}
      {runQ.error && (
        <div className="rounded bg-red-50 text-red-700 text-xs p-3">
          {runQ.error instanceof Error ? runQ.error.message : "Failed to run widget"}
        </div>
      )}
      {runQ.data && (
        <DynamicWidgetChart
          spec={runQ.data.spec}
          columns={runQ.data.columns}
          rows={runQ.data.rows}
          height={230}
        />
      )}
    </div>
  );
}

export function SavedDashboardsPage({ reportingCurrency }: SavedDashboardsPageProps) {
  const qc = useQueryClient();
  const listQ = useQuery({ queryKey: ["saved-widgets"], queryFn: api.listWidgets });
  const delMut = useMutation({
    mutationFn: (id: number) => api.deleteWidget(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved-widgets"] }),
  });

  const widgets = listQ.data?.widgets ?? [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 flex items-center gap-2">
          <LayoutGrid className="w-5 h-5 text-indigo-600" /> Saved Widgets
        </h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Declarative specs re-executed live through your own RBAC &amp; Row-Level Security.
        </p>
      </div>

      {widgets.length === 0 ? (
        <div className="bg-white rounded-xl border border-dashed border-slate-300 p-12 text-center text-sm text-slate-500">
          No pinned widgets yet. Use <strong>Ask DuSense</strong> to generate a chart and click{" "}
          <strong>Pin to Dashboard</strong>.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {widgets.map((w) => (
            <SavedWidgetCard
              key={w.id}
              widget={w}
              reportingCurrency={reportingCurrency}
              onDelete={(id) => delMut.mutate(id)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
