import { formatCompact } from "../../api/client";
import type { WidgetQuerySpec } from "../../api/types";
import { EChartBox } from "./EChartBox";

interface DynamicWidgetChartProps {
  spec: WidgetQuerySpec;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  height?: number;
}

export function DynamicWidgetChart({ spec, columns, rows, height = 260 }: DynamicWidgetChartProps) {
  if (rows.length === 0) {
    return (
      <div className="py-10 text-center text-xs text-slate-400">
        No rows returned for your permitted scope.
      </div>
    );
  }

  const metric = spec.metrics[0];
  const dim = spec.dimensions[0];

  if (spec.chart_type === "kpi" || !dim) {
    const val = rows[0][metric];
    return (
      <div className="py-8 text-center">
        <p className="text-xs uppercase tracking-wider text-slate-500">{metric.replace(/_/g, " ")}</p>
        <p className="text-4xl font-bold text-indigo-700 mt-2">
          {typeof val === "number" ? val.toLocaleString("en-GB", { maximumFractionDigits: 2 }) : String(val ?? "—")}
        </p>
      </div>
    );
  }

  if (spec.chart_type === "table") {
    return (
      <div className="overflow-x-auto max-h-72">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500 border-b border-slate-100">
              {columns.map((c) => (
                <th key={c} className="py-2 pr-3 font-medium">
                  {c.replace(/_/g, " ")}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-50">
            {rows.map((r, i) => (
              <tr key={i}>
                {columns.map((c) => (
                  <td key={c} className="py-1.5 pr-3 text-slate-700 whitespace-nowrap">
                    {typeof r[c] === "number"
                      ? (r[c] as number).toLocaleString("en-GB", { maximumFractionDigits: 2 })
                      : String(r[c] ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (spec.chart_type === "pie") {
    return (
      <EChartBox
        height={height}
        option={{
          tooltip: { trigger: "item" },
          series: [
            {
              type: "pie",
              radius: ["42%", "70%"],
              data: rows.map((r) => ({
                name: String(r[dim] ?? "—"),
                value: Number(r[metric] ?? 0),
              })),
            },
          ],
        }}
      />
    );
  }

  const isLine = spec.chart_type === "line" || spec.chart_type === "area";
  return (
    <EChartBox
      height={height}
      option={{
        tooltip: { trigger: "axis" },
        legend: { bottom: 0, textStyle: { fontSize: 11 } },
        grid: { left: 56, right: 20, top: 18, bottom: 42 },
        xAxis: {
          type: "category",
          data: rows.map((r) => String(r[dim] ?? "—")),
          axisLabel: { fontSize: 10 },
        },
        yAxis: {
          type: "value",
          axisLabel: { fontSize: 10, formatter: (v: number) => formatCompact(v) },
        },
        series: spec.metrics.map((m) => ({
          name: m.replace(/_/g, " "),
          type: isLine ? "line" : "bar",
          smooth: isLine,
          areaStyle: spec.chart_type === "area" ? { opacity: 0.14 } : undefined,
          data: rows.map((r) => Number(r[m] ?? 0)),
        })),
      }}
    />
  );
}
