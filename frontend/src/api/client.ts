import { demoApi } from "./demoData";
import type {
  AiQueryResponse,
  AiStatusResponse,
  AuditLogItem,
  CustomerStoryResponse,
  DataGridResponse,
  FiltersResponse,
  MoDetailResponse,
  MrpOverviewResponse,
  ProductStoryResponse,
  SalesFiltersState,
  SalesOverviewResponse,
  SavedWidgetItem,
  ScheduledDigestItem,
  SemanticCatalogResponse,
  SyncStatusResponse,
  UserPrincipal,
  WidgetQuerySpec,
  WidgetRunResponse,
} from "./types";

async function apiFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

function buildQuery(filters: Partial<SalesFiltersState>): string {
  const params = new URLSearchParams();
  if (filters.companyId !== null && filters.companyId !== undefined) {
    params.set("company_id", String(filters.companyId));
  }
  if (filters.teamId !== null && filters.teamId !== undefined) {
    params.set("team_id", String(filters.teamId));
  }
  if (filters.reportingCurrency) params.set("reporting_currency", filters.reportingCurrency);
  if (filters.dateFrom) params.set("date_from", filters.dateFrom);
  if (filters.dateTo) params.set("date_to", filters.dateTo);
  const s = params.toString();
  return s ? `?${s}` : "";
}

export const IS_DEMO_MODE = import.meta.env.VITE_DEMO_MODE === "true";

const liveApi = {
  me: () => apiFetch<UserPrincipal>("/api/v1/auth/me"),
  login: (email: string, password: string) =>
    apiFetch<{ user: UserPrincipal }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => apiFetch<{ status: string }>("/api/v1/auth/logout", { method: "POST" }),
  salesFilters: () => apiFetch<FiltersResponse>("/api/v1/sales/filters"),
  salesOverview: (filters: SalesFiltersState) =>
    apiFetch<SalesOverviewResponse>(`/api/v1/sales/overview${buildQuery(filters)}`),
  customerStory: (partnerId: number, reportingCurrency: string) =>
    apiFetch<CustomerStoryResponse>(
      `/api/v1/sales/customers/${partnerId}${buildQuery({ reportingCurrency })}`
    ),
  productStory: (productId: number, reportingCurrency: string) =>
    apiFetch<ProductStoryResponse>(
      `/api/v1/sales/products/${productId}${buildQuery({ reportingCurrency })}`
    ),
  salesDataGrid: (body: Record<string, unknown>) =>
    apiFetch<DataGridResponse>("/api/v1/datagrid/sales", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  mrpOverview: (filters: SalesFiltersState) =>
    apiFetch<MrpOverviewResponse>(`/api/v1/mrp/overview${buildQuery(filters)}`),
  moDetail: (productionId: number, reportingCurrency: string) =>
    apiFetch<MoDetailResponse>(
      `/api/v1/mrp/orders/${productionId}${buildQuery({ reportingCurrency })}`
    ),
  mrpDataGrid: (body: Record<string, unknown>) =>
    apiFetch<DataGridResponse>("/api/v1/datagrid/mrp", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  mrpMovesDataGrid: (body: Record<string, unknown>) =>
    apiFetch<DataGridResponse>("/api/v1/datagrid/mrp-moves", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  exportMrp: async (
    body: Record<string, unknown>,
    format: "csv" | "parquet" | "xlsx" | "pdf"
  ) => {
    const res = await fetch("/api/v1/exports/mrp", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...body, format }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail ?? "MRP export failed");
    }
    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") ?? "";
    const match = /filename="([^"]+)"/.exec(disp);
    const filename = match?.[1] ?? `dusense-mrp.${format}`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
  aiStatus: () => apiFetch<AiStatusResponse>("/api/v1/ai/status"),
  aiQuery: (prompt: string, reportingCurrency: string) =>
    apiFetch<AiQueryResponse>("/api/v1/ai/query", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        reporting_currency: reportingCurrency || null,
      }),
    }),
  listWidgets: () => apiFetch<{ widgets: SavedWidgetItem[] }>("/api/v1/dashboards/widgets"),
  saveWidget: (spec: WidgetQuerySpec, isShared = false) =>
    apiFetch<SavedWidgetItem>("/api/v1/dashboards/widgets", {
      method: "POST",
      body: JSON.stringify({ spec, is_shared: isShared }),
    }),
  runWidget: (widgetId: number, reportingCurrency: string) =>
    apiFetch<WidgetRunResponse>(
      `/api/v1/dashboards/widgets/${widgetId}/run${buildQuery({ reportingCurrency })}`,
      { method: "POST" }
    ),
  deleteWidget: (widgetId: number) =>
    apiFetch<{ status: string }>(`/api/v1/dashboards/widgets/${widgetId}`, {
      method: "DELETE",
    }),
  listDigests: () => apiFetch<{ digests: ScheduledDigestItem[] }>("/api/v1/digests"),
  createDigest: (payload: {
    name: string;
    vertical: "sales" | "mrp";
    channel: "email" | "slack";
    recipient: string;
    cron_expr: string;
  }) =>
    apiFetch<ScheduledDigestItem>("/api/v1/digests", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendDigestNow: (id: number) =>
    apiFetch<{ status: string; snapshot_id: string; preview: string }>(
      `/api/v1/digests/${id}/send-now`,
      { method: "POST" }
    ),
  deleteDigest: (id: number) =>
    apiFetch<{ status: string }>(`/api/v1/digests/${id}`, { method: "DELETE" }),
  auditLogs: () => apiFetch<{ logs: AuditLogItem[] }>("/api/v1/system/audit-logs?limit=30"),
  syncStatus: () => apiFetch<SyncStatusResponse>("/api/v1/system/sync-status"),
  semanticCatalogs: () =>
    apiFetch<{ models: SemanticCatalogResponse[] }>("/api/v1/system/semantic-catalog?model=all"),
  rollback: (snapshotId: string) =>
    apiFetch<{ status: string }>(`/api/v1/system/rollback/${encodeURIComponent(snapshotId)}`, {
      method: "POST",
    }),
  syncNow: (fullRefresh = false) =>
    apiFetch<{ status: string; rows_extracted: number; snapshot: { snapshot_id: string } }>(
      `/api/v1/system/sync-now?full_refresh=${fullRefresh}`,
      { method: "POST" }
    ),
  exportSales: async (
    body: Record<string, unknown>,
    format: "csv" | "parquet" | "xlsx" | "pdf"
  ) => {
    const res = await fetch("/api/v1/exports/sales", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...body, format }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail ?? "Export failed");
    }
    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") ?? "";
    const match = /filename="([^"]+)"/.exec(disp);
    const filename = match?.[1] ?? `dusense-sales.${format}`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

export const api = IS_DEMO_MODE ? demoApi : liveApi;

export function formatMoney(value: number | null | undefined, currency: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const code = currency && currency !== "COMPANY_NATIVE" ? currency : "GBP";
  try {
    return new Intl.NumberFormat("en-GB", {
      style: "currency",
      currency: code,
      maximumFractionDigits: Math.abs(value) >= 10_000 ? 0 : 2,
    }).format(value);
  } catch {
    return value.toLocaleString("en-GB", { maximumFractionDigits: 2 });
  }
}

export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("en-GB", { notation: "compact", maximumFractionDigits: 1 }).format(
    value
  );
}
