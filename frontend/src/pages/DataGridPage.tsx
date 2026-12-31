import { useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ArrowUpDown, ChevronLeft, ChevronRight, Download, Search } from "lucide-react";
import { api } from "../api/client";
import type { SalesFiltersState } from "../api/types";

interface DataGridPageProps {
  filters: SalesFiltersState;
  canExport: boolean;
}

const DISPLAY_COLS = [
  "order_name",
  "order_date",
  "order_state",
  "company_name",
  "team_name",
  "customer_name",
  "product_name",
  "sku",
  "qty_ordered",
  "qty_delivered",
  "untaxed_amount_company",
  "invoiced_amount_company",
  "margin_txn",
];

export function DataGridPage({ filters, canExport }: DataGridPageProps) {
  const [search, setSearch] = useState("");
  const [orderState, setOrderState] = useState("");
  const [sortBy, setSortBy] = useState("order_date");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [offset, setOffset] = useState(0);
  const [exportErr, setExportErr] = useState<string | null>(null);
  const limit = 200;

  const queryPayload = useMemo(
    () => ({
      company_id: filters.companyId,
      team_id: filters.teamId,
      date_from: filters.dateFrom || null,
      date_to: filters.dateTo || null,
      order_state: orderState || null,
      search: search || null,
      sort_by: sortBy,
      sort_dir: sortDir,
      limit,
      offset,
    }),
    [filters, orderState, search, sortBy, sortDir, offset]
  );

  const { data, isLoading, isFetching, error } = useQuery({
    queryKey: ["sales-datagrid", queryPayload],
    queryFn: () => api.salesDataGrid(queryPayload),
  });

  const visibleCols = useMemo(() => {
    const allowed = new Set(data?.columns ?? DISPLAY_COLS);
    return DISPLAY_COLS.filter((c) => allowed.has(c));
  }, [data?.columns]);

  const columns = useMemo<ColumnDef<Record<string, unknown>>[]>(
    () =>
      visibleCols.map((col) => ({
        accessorKey: col,
        header: () => (
          <button
            className="inline-flex items-center gap-1 hover:text-indigo-700"
            onClick={() => {
              if (sortBy === col) {
                setSortDir((d) => (d === "asc" ? "desc" : "asc"));
              } else {
                setSortBy(col);
                setSortDir("desc");
              }
              setOffset(0);
            }}
          >
            {col.replace(/_/g, " ")}
            <ArrowUpDown className="w-3 h-3 opacity-60" />
          </button>
        ),
        cell: (info) => {
          const val = info.getValue();
          if (val === null || val === undefined) return <span className="text-slate-300">—</span>;
          if (typeof val === "number") return val.toLocaleString("en-GB", { maximumFractionDigits: 2 });
          return String(val);
        },
      })),
    [visibleCols, sortBy]
  );

  const rows = data?.rows ?? [];
  const table = useReactTable({
    data: rows,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  const parentRef = useRef<HTMLDivElement | null>(null);
  const rowVirtualizer = useVirtualizer({
    count: table.getRowModel().rows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 36,
    overscan: 12,
  });

  async function doExport(format: "csv" | "parquet" | "xlsx" | "pdf") {
    setExportErr(null);
    try {
      await api.exportSales(
        {
          company_id: filters.companyId,
          team_id: filters.teamId,
          date_from: filters.dateFrom || null,
          date_to: filters.dateTo || null,
          order_state: orderState || null,
          search: search || null,
          sort_by: sortBy,
          sort_dir: sortDir,
          snapshot_id: data?.snapshot_id ?? null,
        },
        format
      );
    } catch (err) {
      setExportErr(err instanceof Error ? err.message : "Export failed");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Sales Order Lines DataGrid</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {data
              ? `${data.total_rows.toLocaleString("en-GB")} matching rows · DuckDB slice in ${data.execution_ms} ms · Snapshot ${data.snapshot_id}`
              : "Server-side virtualized DuckDB explorer"}
            {isFetching && !isLoading ? " · Refreshing..." : ""}
          </p>
        </div>

        {canExport && (
          <div className="flex items-center gap-2">
            <button
              onClick={() => doExport("csv")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700"
            >
              <Download className="w-3.5 h-3.5" /> CSV
            </button>
            <button
              onClick={() => doExport("parquet")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 px-3 py-1.5 text-xs font-medium text-indigo-700"
            >
              <Download className="w-3.5 h-3.5" /> Parquet
            </button>
            <button
              onClick={() => doExport("xlsx")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 px-3 py-1.5 text-xs font-medium text-emerald-700"
            >
              <Download className="w-3.5 h-3.5" /> Excel
            </button>
            <button
              onClick={() => doExport("pdf")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 px-3 py-1.5 text-xs font-medium text-rose-700"
            >
              <Download className="w-3.5 h-3.5" /> PDF
            </button>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3 bg-white border border-slate-200 rounded-xl p-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            placeholder="Search order, customer, product or SKU..."
            className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
        <select
          value={orderState}
          onChange={(e) => {
            setOrderState(e.target.value);
            setOffset(0);
          }}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm bg-white"
        >
          <option value="">All states</option>
          <option value="sale">Confirmed (sale)</option>
          <option value="draft">Draft</option>
          <option value="cancel">Cancelled</option>
        </select>
      </div>

      {(error || exportErr) && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {exportErr ?? (error instanceof Error ? error.message : "Query error")}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-sm">
        <div ref={parentRef} className="overflow-auto" style={{ height: 520 }}>
          <table className="w-full text-xs border-collapse min-w-[1100px]">
            <thead className="sticky top-0 z-10 bg-slate-50 border-b border-slate-200">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((h) => (
                    <th
                      key={h.id}
                      className="text-left px-3 py-2.5 font-semibold text-slate-600 uppercase tracking-wide whitespace-nowrap"
                    >
                      {flexRender(h.column.columnDef.header, h.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody
              style={{
                height: `${rowVirtualizer.getTotalSize()}px`,
                position: "relative",
              }}
            >
              {rowVirtualizer.getVirtualItems().map((vRow) => {
                const row = table.getRowModel().rows[vRow.index];
                return (
                  <tr
                    key={row.id}
                    className="border-b border-slate-100 hover:bg-indigo-50/40"
                    style={{
                      position: "absolute",
                      top: 0,
                      left: 0,
                      width: "100%",
                      height: `${vRow.size}px`,
                      transform: `translateY(${vRow.start}px)`,
                      display: "table",
                      tableLayout: "fixed",
                    }}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td
                        key={cell.id}
                        className="px-3 py-2 text-slate-700 truncate whitespace-nowrap"
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
          {isLoading && <div className="p-8 text-center text-sm text-slate-400">Loading rows...</div>}
        </div>

        <div className="flex items-center justify-between px-4 py-2.5 border-t border-slate-200 bg-slate-50 text-xs text-slate-600">
          <span>
            Showing {data && data.total_rows > 0 ? offset + 1 : 0}–
            {data ? Math.min(offset + limit, data.total_rows) : 0} of{" "}
            {data?.total_rows.toLocaleString("en-GB") ?? 0}
          </span>
          <div className="flex items-center gap-2">
            <button
              disabled={offset === 0}
              onClick={() => setOffset((o) => Math.max(0, o - limit))}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40"
            >
              <ChevronLeft className="w-3.5 h-3.5" /> Prev
            </button>
            <button
              disabled={!data || offset + limit >= data.total_rows}
              onClick={() => setOffset((o) => o + limit)}
              className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 disabled:opacity-40"
            >
              Next <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
