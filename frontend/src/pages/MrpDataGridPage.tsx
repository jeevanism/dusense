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

interface MrpDataGridPageProps {
  filters: SalesFiltersState;
  canExport: boolean;
  onOpenMo: (productionId: number) => void;
}

const MO_COLS = [
  "mo_name",
  "start_date",
  "state",
  "company_name",
  "product_name",
  "category_name",
  "qty_planned",
  "qty_produced",
  "scrap_qty",
  "is_on_time",
  "is_outdated_bom",
  "component_cost_company",
  "wo_cost_company",
];

const MOVE_COLS = [
  "move_id",
  "production_id",
  "move_date",
  "move_kind",
  "product_name",
  "qty_done",
  "is_scrap",
  "scrap_reasons",
  "move_value_company",
];

export function MrpDataGridPage({ filters, canExport, onOpenMo }: MrpDataGridPageProps) {
  const [tab, setTab] = useState<"orders" | "moves">("orders");
  const [search, setSearch] = useState("");
  const [state, setState] = useState("");
  const [onlyOutdated, setOnlyOutdated] = useState(false);
  const [onlyScrap, setOnlyScrap] = useState(false);
  const [sortBy, setSortBy] = useState("start_date");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [offset, setOffset] = useState(0);
  const [exportErr, setExportErr] = useState<string | null>(null);
  const limit = 200;

  const payload = useMemo(
    () =>
      tab === "orders"
        ? {
            company_id: filters.companyId,
            date_from: filters.dateFrom || null,
            date_to: filters.dateTo || null,
            state: state || null,
            only_outdated_bom: onlyOutdated,
            search: search || null,
            sort_by: sortBy,
            sort_dir: sortDir,
            limit,
            offset,
          }
        : {
            company_id: filters.companyId,
            date_from: filters.dateFrom || null,
            date_to: filters.dateTo || null,
            only_scrap: onlyScrap,
            search: search || null,
            sort_by: sortBy === "start_date" ? "move_date" : sortBy,
            sort_dir: sortDir,
            limit,
            offset,
          },
    [tab, filters, state, onlyOutdated, onlyScrap, search, sortBy, sortDir, offset]
  );

  const { data, isLoading, error } = useQuery({
    queryKey: ["mrp-datagrid", tab, payload],
    queryFn: () => (tab === "orders" ? api.mrpDataGrid(payload) : api.mrpMovesDataGrid(payload)),
  });

  const visibleCols = useMemo(() => {
    const allowed = new Set(data?.columns ?? (tab === "orders" ? MO_COLS : MOVE_COLS));
    return (tab === "orders" ? MO_COLS : MOVE_COLS).filter((c) => allowed.has(c));
  }, [data?.columns, tab]);

  const columns = useMemo<ColumnDef<Record<string, unknown>>[]>(
    () =>
      visibleCols.map((col) => ({
        accessorKey: col,
        header: () => (
          <button
            className="inline-flex items-center gap-1 hover:text-indigo-700"
            onClick={() => {
              if (sortBy === col) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
              else {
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
          if (typeof val === "boolean") return val ? "Yes" : "No";
          if (typeof val === "number") return val.toLocaleString("en-GB", { maximumFractionDigits: 2 });
          if (col === "mo_name") {
            const pid = Number(info.row.original.production_id);
            return (
              <button
                className="text-indigo-700 font-medium hover:underline"
                onClick={() => onOpenMo(pid)}
              >
                {String(val)}
              </button>
            );
          }
          return String(val);
        },
      })),
    [visibleCols, sortBy, onOpenMo]
  );

  const table = useReactTable({
    data: data?.rows ?? [],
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
      await api.exportMrp({ ...payload, snapshot_id: data?.snapshot_id ?? null }, format);
    } catch (err) {
      setExportErr(err instanceof Error ? err.message : "Export failed");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Manufacturing DataGrid</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {data
              ? `${data.total_rows.toLocaleString("en-GB")} matching rows · DuckDB slice in ${data.execution_ms} ms`
              : "Server-side virtualized DuckDB explorer"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => {
              setTab("orders");
              setOffset(0);
              setSortBy("start_date");
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium ${
              tab === "orders" ? "bg-indigo-600 text-white" : "bg-white border border-slate-300 text-slate-700"
            }`}
          >
            Manufacturing Orders
          </button>
          <button
            onClick={() => {
              setTab("moves");
              setOffset(0);
              setSortBy("move_date");
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium ${
              tab === "moves" ? "bg-indigo-600 text-white" : "bg-white border border-slate-300 text-slate-700"
            }`}
          >
            Component &amp; Scrap Moves
          </button>
          {canExport && tab === "orders" && (
            <>
              <button
                onClick={() => doExport("csv")}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <Download className="w-3.5 h-3.5" /> CSV
              </button>
              <button
                onClick={() => doExport("parquet")}
                className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs text-indigo-700"
              >
                <Download className="w-3.5 h-3.5" /> Parquet
              </button>
              <button
                onClick={() => doExport("xlsx")}
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-700"
              >
                <Download className="w-3.5 h-3.5" /> Excel
              </button>
              <button
                onClick={() => doExport("pdf")}
                className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-xs text-rose-700"
              >
                <Download className="w-3.5 h-3.5" /> PDF
              </button>
            </>
          )}
        </div>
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
            placeholder={tab === "orders" ? "Search MO, product, category..." : "Search component or scrap reason..."}
            className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-slate-300 text-sm"
          />
        </div>
        {tab === "orders" ? (
          <>
            <select
              value={state}
              onChange={(e) => {
                setState(e.target.value);
                setOffset(0);
              }}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm bg-white"
            >
              <option value="">All states</option>
              <option value="done">Done</option>
              <option value="progress">In Progress</option>
              <option value="confirmed">Confirmed</option>
              <option value="cancel">Cancelled</option>
            </select>
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={onlyOutdated}
                onChange={(e) => {
                  setOnlyOutdated(e.target.checked);
                  setOffset(0);
                }}
              />
              Outdated BoM only
            </label>
          </>
        ) : (
          <label className="inline-flex items-center gap-1.5 text-xs text-rose-700">
            <input
              type="checkbox"
              checked={onlyScrap}
              onChange={(e) => {
                setOnlyScrap(e.target.checked);
                setOffset(0);
              }}
            />
            Scrap moves only
          </label>
        )}
      </div>

      {(error || exportErr) && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {exportErr ?? (error instanceof Error ? error.message : "Query error")}
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-sm">
        <div ref={parentRef} className="overflow-auto" style={{ height: 500 }}>
          <table className="w-full text-xs border-collapse min-w-[1000px]">
            <thead className="sticky top-0 z-10 bg-slate-50 border-b border-slate-200">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((h) => (
                    <th key={h.id} className="text-left px-3 py-2.5 font-semibold text-slate-600 uppercase whitespace-nowrap">
                      {flexRender(h.column.columnDef.header, h.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody style={{ height: `${rowVirtualizer.getTotalSize()}px`, position: "relative" }}>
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
                      <td key={cell.id} className="px-3 py-2 text-slate-700 truncate whitespace-nowrap">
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
          <div className="flex flex-wrap items-center gap-2">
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
