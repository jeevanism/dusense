import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { BarChart3, Database, Factory, LayoutGrid, LogOut, Sparkles, Table2 } from "lucide-react";
import { api, IS_DEMO_MODE } from "./api/client";
import type { SalesFiltersState, UserPrincipal } from "./api/types";
import { AiAssistantPage } from "./pages/AiAssistantPage";
import { CustomerStoryPage } from "./pages/CustomerStoryPage";
import { DataGridPage } from "./pages/DataGridPage";
import { LoginPage } from "./pages/LoginPage";
import { ManufacturingPage } from "./pages/ManufacturingPage";
import { MoDetailPage } from "./pages/MoDetailPage";
import { MrpDataGridPage } from "./pages/MrpDataGridPage";
import { ProductStoryPage } from "./pages/ProductStoryPage";
import { SalesDashboardPage } from "./pages/SalesDashboardPage";
import { SavedDashboardsPage } from "./pages/SavedDashboardsPage";
import { SystemPage } from "./pages/SystemPage";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
});

type ViewState =
  | { kind: "sales" }
  | { kind: "datagrid" }
  | { kind: "mrp" }
  | { kind: "mrp_grid" }
  | { kind: "mo"; productionId: number }
  | { kind: "ai" }
  | { kind: "saved" }
  | { kind: "system" }
  | { kind: "customer"; partnerId: number }
  | { kind: "product"; productId: number };

function Shell() {
  const [user, setUser] = useState<UserPrincipal | null | undefined>(undefined);
  const [view, setView] = useState<ViewState>({ kind: "sales" });
  const [filters, setFilters] = useState<SalesFiltersState>({
    companyId: null,
    teamId: null,
    reportingCurrency: "",
    dateFrom: "",
    dateTo: "",
  });

  useEffect(() => {
    api
      .me()
      .then((u) => {
        setUser(u);
        if (!u.permissions.includes("sales:read") && u.permissions.includes("mrp:read")) {
          setView({ kind: "mrp" });
        }
      })
      .catch(() => setUser(null));
  }, []);

  const canSales = Boolean(user?.permissions.includes("sales:read"));
  const canMrp = Boolean(user?.permissions.includes("mrp:read"));

  const filtersQ = useQuery({
    queryKey: ["sales-filters"],
    queryFn: api.salesFilters,
    enabled: Boolean(user && canSales),
  });

  if (user === undefined) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Loading DuSense...
      </div>
    );
  }

  if (user === null) {
    return (
      <LoginPage
        onSuccess={(u) => {
          setUser(u);
          if (!u.permissions.includes("sales:read") && u.permissions.includes("mrp:read")) {
            setView({ kind: "mrp" });
          } else {
            setView({ kind: "sales" });
          }
        }}
      />
    );
  }

  async function handleLogout() {
    await api.logout().catch(() => undefined);
    queryClient.clear();
    setUser(null);
  }

  const canExport = user.permissions.includes("export:run");
  const canAdminSync = user.permissions.includes("admin:sync");
  const canAdminUsers = user.permissions.includes("admin:users");
  const canAi = user.permissions.includes("ai:use");
  const canManageDashboards = user.permissions.includes("dashboard:manage");
  const isSalesView = view.kind === "sales" || view.kind === "customer" || view.kind === "product";
  const isMrpView = view.kind === "mrp" || view.kind === "mo";

  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="w-60 bg-slate-950 text-slate-200 flex flex-col shrink-0">
        <div className="px-5 py-5 border-b border-slate-800">
          <div className="text-xl font-bold text-white tracking-tight">DuSense</div>
          <div className="text-[11px] text-slate-400 mt-0.5">Make sense of your Odoo data.</div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-1 text-sm">
          {canSales && (
            <>
              <button
                onClick={() => setView({ kind: "sales" })}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
                  isSalesView ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                <BarChart3 className="w-4 h-4" /> Sales Analytics
              </button>
              <button
                onClick={() => setView({ kind: "datagrid" })}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
                  view.kind === "datagrid" ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                <Table2 className="w-4 h-4" /> Sales DataGrid
              </button>
            </>
          )}
          {canMrp && (
            <>
              <button
                onClick={() => setView({ kind: "mrp" })}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
                  isMrpView ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                <Factory className="w-4 h-4" /> Manufacturing
              </button>
              <button
                onClick={() => setView({ kind: "mrp_grid" })}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
                  view.kind === "mrp_grid" ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                <Table2 className="w-4 h-4" /> MRP DataGrid
              </button>
            </>
          )}
          {canAi && (
            <button
              onClick={() => setView({ kind: "ai" })}
              className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
                view.kind === "ai" ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Sparkles className="w-4 h-4" /> Ask DuSense
            </button>
          )}
          <button
            onClick={() => setView({ kind: "saved" })}
            className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
              view.kind === "saved" ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            <LayoutGrid className="w-4 h-4" /> Saved Widgets
          </button>
          <button
            onClick={() => setView({ kind: "system" })}
            className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg transition ${
              view.kind === "system" ? "bg-indigo-600 text-white" : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            <Database className="w-4 h-4" /> Sync &amp; System
          </button>
        </nav>

        <div className="p-4 border-t border-slate-800 text-xs">
          <div className="font-medium text-white truncate">{user.full_name}</div>
          <div className="text-slate-400 truncate">{user.role_name}</div>
          <button
            onClick={handleLogout}
            className="mt-3 w-full flex items-center justify-center gap-1.5 rounded-lg border border-slate-700 py-1.5 text-slate-300 hover:bg-slate-800"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign out
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        {IS_DEMO_MODE && (
          <div className="bg-amber-50 border-b border-amber-200 px-6 py-2 text-xs text-amber-900 flex flex-wrap items-center justify-between gap-2">
            <span>
              <strong>Interactive Demo (sample data)</strong> · Static preview running in your browser with no live Odoo or DuckDB backend connected.
            </span>
            <a
              href="https://github.com/jeevanism/dusense"
              target="_blank"
              rel="noreferrer"
              className="font-semibold underline hover:text-amber-700"
            >
              View source on GitHub
            </a>
          </div>
        )}
        {view.kind !== "system" && filtersQ.data && (
          <header className="bg-white border-b border-slate-200 px-6 py-3 flex flex-wrap items-center gap-3">
            <select
              value={filters.companyId ?? ""}
              onChange={(e) =>
                setFilters((f) => ({ ...f, companyId: e.target.value ? Number(e.target.value) : null }))
              }
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="">All permitted companies</option>
              {filtersQ.data.companies.map((c) => (
                <option key={c.company_id} value={c.company_id}>
                  {c.company_name} ({c.company_currency_code})
                </option>
              ))}
            </select>

            {(isSalesView || view.kind === "datagrid") && (
              <select
                value={filters.teamId ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({ ...f, teamId: e.target.value ? Number(e.target.value) : null }))
                }
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
              >
                <option value="">All permitted teams</option>
                {filtersQ.data.teams.map((t) => (
                  <option key={t.team_id} value={t.team_id}>
                    {t.team_name}
                  </option>
                ))}
              </select>
            )}

            <select
              value={filters.reportingCurrency}
              onChange={(e) => setFilters((f) => ({ ...f, reportingCurrency: e.target.value }))}
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
            >
              <option value="">Company native currency</option>
              {filtersQ.data.currencies.map((c) => (
                <option key={c.code} value={c.code}>
                  Convert to {c.code} ({c.symbol})
                </option>
              ))}
            </select>

            <input
              type="date"
              value={filters.dateFrom}
              onChange={(e) => setFilters((f) => ({ ...f, dateFrom: e.target.value }))}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
            />
            <span className="text-xs text-slate-400">to</span>
            <input
              type="date"
              value={filters.dateTo}
              onChange={(e) => setFilters((f) => ({ ...f, dateTo: e.target.value }))}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs bg-white"
            />
          </header>
        )}

        <main className="p-6 max-w-[1440px] w-full mx-auto">
          {view.kind === "sales" && (
            <SalesDashboardPage
              filters={filters}
              onOpenCustomer={(partnerId) => setView({ kind: "customer", partnerId })}
              onOpenProduct={(productId) => setView({ kind: "product", productId })}
            />
          )}
          {view.kind === "customer" && (
            <CustomerStoryPage
              partnerId={view.partnerId}
              reportingCurrency={filters.reportingCurrency}
              onBack={() => setView({ kind: "sales" })}
              onOpenProduct={(productId) => setView({ kind: "product", productId })}
            />
          )}
          {view.kind === "product" && (
            <ProductStoryPage
              productId={view.productId}
              reportingCurrency={filters.reportingCurrency}
              onBack={() => setView({ kind: "sales" })}
              onOpenCustomer={(partnerId) => setView({ kind: "customer", partnerId })}
            />
          )}
          {view.kind === "datagrid" && <DataGridPage filters={filters} canExport={canExport} />}
          {view.kind === "mrp" && (
            <ManufacturingPage
              filters={filters}
              onOpenMo={(productionId) => setView({ kind: "mo", productionId })}
            />
          )}
          {view.kind === "mo" && (
            <MoDetailPage
              productionId={view.productionId}
              reportingCurrency={filters.reportingCurrency}
              onBack={() => setView({ kind: "mrp" })}
              onOpenCustomer={(partnerId) => setView({ kind: "customer", partnerId })}
            />
          )}
          {view.kind === "mrp_grid" && (
            <MrpDataGridPage
              filters={filters}
              canExport={canExport}
              onOpenMo={(productionId) => setView({ kind: "mo", productionId })}
            />
          )}
          {view.kind === "ai" && (
            <AiAssistantPage
              reportingCurrency={filters.reportingCurrency}
              canManageDashboards={canManageDashboards}
            />
          )}
          {view.kind === "saved" && (
            <SavedDashboardsPage reportingCurrency={filters.reportingCurrency} />
          )}
          {view.kind === "system" && (
            <SystemPage
              canAdminSync={canAdminSync}
              canAdminUsers={canAdminUsers}
              canExport={canExport}
            />
          )}
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Shell />
    </QueryClientProvider>
  );
}
