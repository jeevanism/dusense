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

const SNAPSHOT_ID = "20261231T020000Z-demo01";

const FX_FROM_GBP: Record<string, number> = {
  GBP: 1,
  USD: 1.27,
  EUR: 1.17,
};

function fxRate(currency: string): number {
  if (!currency || currency === "COMPANY_NATIVE") return 1;
  return FX_FROM_GBP[currency] ?? 1;
}

function currencyLabel(currency: string): string {
  return currency && currency !== "COMPANY_NATIVE" ? currency : "GBP";
}

function round2(n: number): number {
  return Math.round(n * 100) / 100;
}

function filterScale(filters: Partial<SalesFiltersState>): number {
  let s = 1;
  if (filters.companyId === 1) s *= 0.62;
  else if (filters.companyId === 2) s *= 0.38;
  if (filters.teamId === 1) s *= 0.44;
  else if (filters.teamId === 2) s *= 0.31;
  else if (filters.teamId === 3) s *= 0.25;
  return s;
}

export const DEMO_USER: UserPrincipal = {
  user_id: 1,
  email: "demo@dusense.local",
  full_name: "Demo Executive",
  role_name: "Demo Viewer (All Sample Permissions)",
  permissions: [
    "sales:read",
    "mrp:read",
    "cost:read",
    "export:run",
    "ai:use",
    "dashboard:manage",
    "admin:sync",
    "admin:users",
  ],
  allowed_company_ids: [1, 2],
  allowed_sales_team_ids: [1, 2, 3],
};

const COMPANIES = [
  { company_id: 1, company_name: "DuSense UK Ltd", company_currency_code: "GBP" },
  { company_id: 2, company_name: "DuSense Europe GmbH", company_currency_code: "EUR" },
];

const TEAMS = [
  { team_id: 1, team_name: "Direct Enterprise" },
  { team_id: 2, team_name: "Channel Partners" },
  { team_id: 3, team_name: "eCommerce & Inbound" },
];

const CUSTOMERS = [
  { partner_id: 101, customer_name: "Northbridge Manufacturing Ltd", country_code: "GB", share: 0.145, orders: 142, last: "2026-12-28", days: 3 },
  { partner_id: 102, customer_name: "AlpenTech Industrial GmbH", country_code: "DE", share: 0.118, orders: 118, last: "2026-12-22", days: 9 },
  { partner_id: 103, customer_name: "Sterling Robotics Group", country_code: "GB", share: 0.097, orders: 96, last: "2026-12-19", days: 12 },
  { partner_id: 104, customer_name: "Nordic Precision AB", country_code: "SE", share: 0.084, orders: 81, last: "2026-11-04", days: 57 },
  { partner_id: 105, customer_name: "Atlas Logistics BV", country_code: "NL", share: 0.072, orders: 74, last: "2026-12-26", days: 5 },
  { partner_id: 106, customer_name: "Caledonia Packaging Co", country_code: "GB", share: 0.066, orders: 68, last: "2026-09-12", days: 110 },
  { partner_id: 107, customer_name: "Veloce Components Srl", country_code: "IT", share: 0.059, orders: 59, last: "2026-12-15", days: 16 },
  { partner_id: 108, customer_name: "Meridian Energy Systems", country_code: "IE", share: 0.051, orders: 52, last: "2026-12-27", days: 4 },
];

const PRODUCTS = [
  { product_id: 201, sku: "PRD-CTRL-400", product_name: "PLC Controller Module v4", category_name: "Industrial Electronics", category_path: "All / Manufacturing / Industrial Electronics", share: 0.21, qty: 4120 },
  { product_id: 202, sku: "PRD-SENS-120", product_name: "Optical Flow Sensor Pro", category_name: "Sensors", category_path: "All / Manufacturing / Sensors", share: 0.165, qty: 8640 },
  { product_id: 203, sku: "PRD-DRIV-850", product_name: "Servo Drive Assembly 850W", category_name: "Motion Control", category_path: "All / Manufacturing / Motion Control", share: 0.145, qty: 2150 },
  { product_id: 204, sku: "PRD-ENCL-IP67", product_name: "Aluminum IP67 Enclosure", category_name: "Enclosures", category_path: "All / Hardware / Enclosures", share: 0.115, qty: 12400 },
  { product_id: 205, sku: "PRD-PSU-24V", product_name: "DIN Rail Power Supply 24V", category_name: "Power Systems", category_path: "All / Hardware / Power Systems", share: 0.095, qty: 9380 },
  { product_id: 206, sku: "PRD-HARN-08", product_name: "Shielded Cable Harness 8m", category_name: "Cabling", category_path: "All / Consumables / Cabling", share: 0.075, qty: 18900 },
];

const MONTHS = [
  "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06",
  "2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12",
];

const MONTHLY_WEIGHTS = [0.068, 0.071, 0.079, 0.082, 0.085, 0.088, 0.080, 0.077, 0.089, 0.093, 0.096, 0.092];

const SALES_ROWS: Array<Record<string, unknown>> = Array.from({ length: 180 }, (_, idx) => {
  const c = CUSTOMERS[idx % CUSTOMERS.length];
  const p = PRODUCTS[idx % PRODUCTS.length];
  const t = TEAMS[idx % TEAMS.length];
  const comp = COMPANIES[idx % COMPANIES.length];
  const mIdx = idx % 12;
  const day = String(((idx * 7) % 26) + 1).padStart(2, "0");
  const state = idx % 17 === 0 ? "cancel" : idx % 9 === 0 ? "draft" : "sale";
  const qty = 5 + ((idx * 3) % 45);
  const unitPrice = 95 + ((idx * 37) % 420);
  const untaxed = round2(qty * unitPrice);
  const delivered = state === "sale" ? Math.max(0, qty - (idx % 4)) : 0;
  const invoiced = state === "sale" ? round2(untaxed * (idx % 3 === 0 ? 1 : 0.72)) : 0;
  return {
    order_name: `S${String(2026000 + idx).padStart(7, "0")}`,
    order_date: `${MONTHS[mIdx]}-${day}`,
    order_state: state,
    company_id: comp.company_id,
    company_name: comp.company_name,
    team_id: t.team_id,
    team_name: t.team_name,
    customer_name: c.customer_name,
    product_name: p.product_name,
    sku: p.sku,
    qty_ordered: qty,
    qty_delivered: delivered,
    untaxed_amount_company: untaxed,
    invoiced_amount_company: invoiced,
    margin_txn: round2(untaxed * 0.28),
  };
});

const MO_STATES = ["done", "done", "done", "progress", "confirmed", "draft"] as const;

const MRP_ORDERS: Array<Record<string, unknown>> = Array.from({ length: 84 }, (_, idx) => {
  const comp = COMPANIES[idx % COMPANIES.length];
  const p = PRODUCTS[idx % PRODUCTS.length];
  const state = MO_STATES[idx % MO_STATES.length];
  const mIdx = idx % 12;
  const day = String(((idx * 5) % 25) + 1).padStart(2, "0");
  const planned = 40 + ((idx * 15) % 200);
  const produced = state === "done" ? planned : state === "progress" ? Math.round(planned * 0.55) : 0;
  const scrap = idx % 4 === 0 ? Math.max(1, Math.round(planned * 0.03)) : 0;
  const onTime = state === "done" ? idx % 7 !== 0 : null;
  const outdated = idx % 11 === 0;
  const compCost = round2(planned * (42 + (idx % 19) * 3.5));
  const woCost = round2(planned * (11 + (idx % 8) * 1.8));
  return {
    production_id: 5000 + idx,
    mo_name: `WH/MO/${String(10400 + idx)}`,
    company_id: comp.company_id,
    company_name: comp.company_name,
    product_id: p.product_id,
    product_name: p.product_name,
    category_name: p.category_name,
    state,
    start_date: `${MONTHS[mIdx]}-${day}`,
    deadline_date: `${MONTHS[Math.min(11, mIdx)]}-${String(Math.min(28, Number(day) + 3)).padStart(2, "0")}`,
    qty_planned: planned,
    qty_produced: produced,
    scrap_qty: scrap,
    is_on_time: onTime,
    is_outdated_bom: outdated,
    sale_line_id: idx % 3 === 0 ? 9000 + idx : null,
    component_cost_company: compCost,
    wo_cost_company: woCost,
  };
});

const SCRAP_REASONS = ["Calibration Fault", "Damaged in Transit", "Solder Bridge", "Material Defect"];

const MRP_MOVES: Array<Record<string, unknown>> = Array.from({ length: 120 }, (_, idx) => {
  const mo = MRP_ORDERS[idx % MRP_ORDERS.length];
  const p = PRODUCTS[(idx + 2) % PRODUCTS.length];
  const isScrap = idx % 6 === 0;
  const qty = 5 + ((idx * 4) % 60);
  return {
    move_id: 80000 + idx,
    production_id: mo.production_id,
    move_date: mo.start_date,
    move_kind: isScrap ? "scrap" : idx % 2 === 0 ? "component" : "finished",
    product_name: p.product_name,
    qty_done: qty,
    is_scrap: isScrap,
    scrap_reasons: isScrap ? SCRAP_REASONS[idx % SCRAP_REASONS.length] : null,
    move_value_company: round2(qty * (18 + (idx % 12) * 2.5)),
  };
});

let demoLoggedIn = true;
let demoWidgets: SavedWidgetItem[] = [
  {
    id: 1,
    owner_user_id: 1,
    is_owner: true,
    title: "Monthly Confirmed Order Value",
    chart_type: "line",
    is_shared: true,
    created_at: "2026-12-28T10:15:00Z",
    spec: {
      model: "sales_order_lines",
      title: "Monthly Confirmed Order Value",
      chart_type: "line",
      metrics: ["confirmed_order_value"],
      dimensions: ["order_month"],
      date_from: null,
      date_to: null,
      company_id: null,
      team_id: null,
      state: "sale",
      reporting_currency: "GBP",
      limit: 12,
    },
  },
  {
    id: 2,
    owner_user_id: 1,
    is_owner: true,
    title: "Manufacturing Output by State",
    chart_type: "bar",
    is_shared: true,
    created_at: "2026-12-29T14:40:00Z",
    spec: {
      model: "mrp_production",
      title: "Manufacturing Output by State",
      chart_type: "bar",
      metrics: ["qty_produced"],
      dimensions: ["state"],
      date_from: null,
      date_to: null,
      company_id: null,
      team_id: null,
      state: null,
      reporting_currency: "GBP",
      limit: 10,
    },
  },
];

let demoDigests: ScheduledDigestItem[] = [
  {
    id: 1,
    name: "Weekly Executive Sales Pack",
    vertical: "sales",
    channel: "email",
    recipient: "leadership@demo-company.example",
    cron_expr: "0 8 * * 1",
    reporting_currency: "GBP",
    is_active: true,
    last_sent_at: "2026-12-28T08:00:00Z",
    last_status: "sent (demo)",
  },
  {
    id: 2,
    name: "Daily Plant Scrap Alert",
    vertical: "mrp",
    channel: "slack",
    recipient: "https://hooks.slack.com/services/***/***",
    cron_expr: "0 7 * * *",
    reporting_currency: "GBP",
    is_active: true,
    last_sent_at: "2026-12-30T07:00:00Z",
    last_status: "sent (demo)",
  },
];

let demoAudit: AuditLogItem[] = [
  { id: 3, user_id: 1, action: "sync.publish", resource: SNAPSHOT_ID, details: { rows: 1000000, profile: "pg_backup_clone" }, created_at: "2026-12-31T02:04:12Z" },
  { id: 2, user_id: 1, action: "export.csv", resource: "sales_order_lines", details: { rows: 12450, snapshot_id: SNAPSHOT_ID }, created_at: "2026-12-30T16:22:08Z" },
  { id: 1, user_id: 1, action: "auth.login", resource: "demo@dusense.local", details: { mode: "static_demo" }, created_at: "2026-12-31T08:00:00Z" },
];

function triggerSampleDownload(rows: Array<Record<string, unknown>>, filename: string): void {
  const cols = rows.length > 0 ? Object.keys(rows[0]) : ["note"];
  const header = cols.join(",");
  const lines = rows.slice(0, 50).map((r) =>
    cols.map((c) => JSON.stringify(r[c] ?? "")).join(",")
  );
  const content = [header, ...lines].join("\n");
  const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function paginateAndFilter(
  source: Array<Record<string, unknown>>,
  body: Record<string, unknown>,
  searchFields: string[]
): DataGridResponse {
  const search = String(body.search ?? "").trim().toLowerCase();
  const state = String(body.state ?? body.order_state ?? "").trim();
  const companyId = body.company_id ? Number(body.company_id) : null;
  const teamId = body.team_id ? Number(body.team_id) : null;
  const onlyOutdated = Boolean(body.only_outdated_bom);
  const onlyScrap = Boolean(body.only_scrap);
  const sortBy = String(body.sort_by ?? "");
  const sortDir = String(body.sort_dir ?? "desc") === "asc" ? 1 : -1;
  const limit = Number(body.limit ?? 200);
  const offset = Number(body.offset ?? 0);

  let filtered = source.filter((row) => {
    if (companyId && row.company_id !== undefined && row.company_id !== companyId) return false;
    if (teamId && row.team_id !== undefined && row.team_id !== teamId) return false;
    if (state && (row.order_state ?? row.state) !== state) return false;
    if (onlyOutdated && !row.is_outdated_bom) return false;
    if (onlyScrap && !row.is_scrap) return false;
    if (search) {
      const hit = searchFields.some((f) => String(row[f] ?? "").toLowerCase().includes(search));
      if (!hit) return false;
    }
    return true;
  });

  if (sortBy) {
    filtered = [...filtered].sort((a, b) => {
      const av = a[sortBy] ?? "";
      const bv = b[sortBy] ?? "";
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * sortDir;
      return String(av).localeCompare(String(bv)) * sortDir;
    });
  }

  return {
    snapshot_id: SNAPSHOT_ID,
    execution_ms: 11.4,
    total_rows: filtered.length,
    limit,
    offset,
    columns: source.length > 0 ? Object.keys(source[0]) : [],
    rows: filtered.slice(offset, offset + limit),
  };
}

export const demoApi = {
  me: async (): Promise<UserPrincipal> => {
    if (!demoLoggedIn) throw new Error("Signed out");
    return DEMO_USER;
  },
  login: async (_email: string, _password: string): Promise<{ user: UserPrincipal }> => {
    demoLoggedIn = true;
    return { user: DEMO_USER };
  },
  logout: async (): Promise<{ status: string }> => {
    demoLoggedIn = false;
    return { status: "ok" };
  },
  salesFilters: async (): Promise<FiltersResponse> => ({
    snapshot_id: SNAPSHOT_ID,
    companies: COMPANIES,
    teams: TEAMS,
    currencies: [
      { code: "GBP", symbol: "£" },
      { code: "USD", symbol: "$" },
      { code: "EUR", symbol: "€" },
    ],
    date_bounds: { min: "2026-01-01", max: "2026-12-31" },
  }),
  salesOverview: async (filters: SalesFiltersState): Promise<SalesOverviewResponse> => {
    const scale = filterScale(filters);
    const fx = fxRate(filters.reportingCurrency);
    const confirmed = round2(18_420_000 * scale * fx);
    const delivered = round2(16_950_000 * scale * fx);
    const invoiced = round2(15_810_000 * scale * fx);
    const orders = Math.max(12, Math.round(4_820 * scale));
    const filteredTeams = filters.teamId ? TEAMS.filter((t) => t.team_id === filters.teamId) : TEAMS;

    return {
      snapshot_id: SNAPSHOT_ID,
      execution_ms: 3.4,
      reporting_currency: currencyLabel(filters.reportingCurrency),
      show_margin: true,
      previous_period_delta_pct: 14.2,
      kpis: {
        confirmed_order_value: confirmed,
        delivered_value: delivered,
        invoiced_sales: invoiced,
        order_count: orders,
        avg_order_value: round2(confirmed / orders),
        active_customers: Math.max(8, Math.round(642 * scale)),
        cancelled_orders: Math.max(2, Math.round(138 * scale)),
        estimated_margin: round2(confirmed * 0.285),
        missing_fx_rates: 0,
      },
      monthly_trend: MONTHS.map((month, i) => ({
        month,
        confirmed_order_value: round2(confirmed * MONTHLY_WEIGHTS[i]),
        invoiced_sales: round2(invoiced * MONTHLY_WEIGHTS[i]),
        order_count: Math.max(1, Math.round(orders * MONTHLY_WEIGHTS[i])),
      })),
      by_channel: filteredTeams.map((t, i) => {
        const share = filteredTeams.length === 1 ? 1 : [0.44, 0.31, 0.25][i] ?? 0.3;
        return {
          team_id: t.team_id,
          team_name: t.team_name,
          confirmed_order_value: round2(confirmed * share),
          order_count: Math.max(1, Math.round(orders * share)),
        };
      }),
      top_customers: CUSTOMERS.map((c) => ({
        partner_id: c.partner_id,
        customer_name: c.customer_name,
        country_code: c.country_code,
        confirmed_order_value: round2(confirmed * c.share),
        order_count: Math.max(1, Math.round(c.orders * scale)),
        last_order_date: c.last,
      })),
      top_products: PRODUCTS.map((p) => ({
        product_id: p.product_id,
        sku: p.sku,
        product_name: p.product_name,
        category_name: p.category_name,
        confirmed_order_value: round2(confirmed * p.share),
        qty_ordered: Math.max(1, Math.round(p.qty * scale)),
      })),
    };
  },
  customerStory: async (partnerId: number, reportingCurrency: string): Promise<CustomerStoryResponse> => {
    const c = CUSTOMERS.find((x) => x.partner_id === partnerId) ?? CUSTOMERS[0];
    const fx = fxRate(reportingCurrency);
    const total = round2(18_420_000 * c.share * fx);
    return {
      snapshot_id: SNAPSHOT_ID,
      partner_id: c.partner_id,
      reporting_currency: currencyLabel(reportingCurrency),
      days_since_last_order: c.days,
      summary: {
        customer_name: c.customer_name,
        country_code: c.country_code,
        confirmed_order_value: total,
        invoiced_sales: round2(total * 0.88),
        order_count: c.orders,
        avg_order_value: round2(total / c.orders),
        last_order_date: c.last,
      },
      monthly_trend: MONTHS.map((month, i) => ({
        month,
        confirmed_order_value: round2(total * MONTHLY_WEIGHTS[i]),
        order_count: Math.max(1, Math.round(c.orders * MONTHLY_WEIGHTS[i])),
      })),
      top_products: PRODUCTS.slice(0, 5).map((p, i) => ({
        product_id: p.product_id,
        sku: p.sku,
        product_name: p.product_name,
        category_name: p.category_name,
        confirmed_order_value: round2(total * [0.32, 0.24, 0.18, 0.14, 0.12][i]),
        qty_ordered: Math.round(p.qty * c.share),
      })),
      recent_lines: Array.from({ length: 10 }, (_, i) => {
        const p = PRODUCTS[i % PRODUCTS.length];
        const qty = 8 + i * 3;
        return {
          sale_line_id: 40000 + i,
          order_name: `S2026${String(910 + i)}`,
          order_date: `2026-${String(12 - Math.floor(i / 2)).padStart(2, "0")}-${String(28 - i * 2).padStart(2, "0")}`,
          order_state: i === 6 ? "cancel" : "sale",
          product_name: p.product_name,
          qty_ordered: qty,
          amount: round2(qty * (165 + i * 28) * fx),
        };
      }),
    };
  },
  productStory: async (productId: number, reportingCurrency: string): Promise<ProductStoryResponse> => {
    const p = PRODUCTS.find((x) => x.product_id === productId) ?? PRODUCTS[0];
    const fx = fxRate(reportingCurrency);
    const total = round2(18_420_000 * p.share * fx);
    return {
      snapshot_id: SNAPSHOT_ID,
      product_id: p.product_id,
      reporting_currency: currencyLabel(reportingCurrency),
      summary: {
        product_name: p.product_name,
        sku: p.sku,
        category_path: p.category_path,
        confirmed_order_value: total,
        qty_ordered: p.qty,
        order_count: Math.round(p.qty / 6.5),
        customer_count: 148,
      },
      monthly_trend: MONTHS.map((month, i) => ({
        month,
        confirmed_order_value: round2(total * MONTHLY_WEIGHTS[i]),
        qty_ordered: Math.round(p.qty * MONTHLY_WEIGHTS[i]),
      })),
      top_customers: CUSTOMERS.slice(0, 6).map((c) => ({
        partner_id: c.partner_id,
        customer_name: c.customer_name,
        country_code: c.country_code,
        confirmed_order_value: round2(total * c.share * 1.4),
        qty_ordered: Math.round(p.qty * c.share * 1.4),
      })),
    };
  },
  salesDataGrid: async (body: Record<string, unknown>): Promise<DataGridResponse> =>
    paginateAndFilter(SALES_ROWS, body, ["order_name", "customer_name", "product_name", "sku"]),
  mrpOverview: async (filters: SalesFiltersState): Promise<MrpOverviewResponse> => {
    const scale = filters.companyId === 1 ? 0.62 : filters.companyId === 2 ? 0.38 : 1;
    const fx = fxRate(filters.reportingCurrency);
    const moCount = Math.round(1_280 * scale);
    const planned = Math.round(92_400 * scale);
    const produced = Math.round(88_150 * scale);
    const scrap = Math.round(1_920 * scale);
    const compCost = round2(4_210_000 * scale * fx);
    const woCost = round2(1_140_000 * scale * fx);
    return {
      snapshot_id: SNAPSHOT_ID,
      execution_ms: 2.9,
      reporting_currency: currencyLabel(filters.reportingCurrency),
      show_costs: true,
      kpis: {
        mo_count: moCount,
        qty_planned: planned,
        qty_produced: produced,
        on_time_rate_pct: 91.4,
        scrap_qty: scrap,
        outdated_bom_count: Math.round(37 * scale),
        linked_to_sale_count: Math.round(418 * scale),
        missing_fx_rates: 0,
        component_cost: compCost,
        scrap_value: round2(96_500 * scale * fx),
        wo_cost: woCost,
        unit_mfg_cost: round2((compCost + woCost) / Math.max(1, produced)),
      },
      monthly_trend: MONTHS.map((month, i) => ({
        month,
        mo_count: Math.round(moCount * MONTHLY_WEIGHTS[i]),
        qty_produced: Math.round(produced * MONTHLY_WEIGHTS[i]),
        scrap_qty: Math.round(scrap * MONTHLY_WEIGHTS[i]),
      })),
      by_state: [
        { state: "done", mo_count: Math.round(moCount * 0.72), qty_produced: Math.round(produced * 0.92) },
        { state: "progress", mo_count: Math.round(moCount * 0.11), qty_produced: Math.round(produced * 0.08) },
        { state: "confirmed", mo_count: Math.round(moCount * 0.12), qty_produced: 0 },
        { state: "draft", mo_count: Math.round(moCount * 0.05), qty_produced: 0 },
      ],
      workcenter_load: [
        { workcenter_name: "CNC Machining Cell A", workorder_count: Math.round(310 * scale), expected_min: Math.round(14200 * scale), real_min: Math.round(15150 * scale) },
        { workcenter_name: "PCB Assembly Line 1", workorder_count: Math.round(420 * scale), expected_min: Math.round(18900 * scale), real_min: Math.round(17820 * scale) },
        { workcenter_name: "QA & Burn-In Rig", workorder_count: Math.round(290 * scale), expected_min: Math.round(9800 * scale), real_min: Math.round(10410 * scale) },
        { workcenter_name: "Final Pack & Calibration", workorder_count: Math.round(260 * scale), expected_min: Math.round(7400 * scale), real_min: Math.round(7190 * scale) },
      ],
      scrap_by_reason: [
        { reason: "Calibration Fault", move_count: 38, scrap_qty: Math.round(scrap * 0.34) },
        { reason: "Material Defect", move_count: 29, scrap_qty: Math.round(scrap * 0.28) },
        { reason: "Solder Bridge", move_count: 24, scrap_qty: Math.round(scrap * 0.22) },
        { reason: "Damaged in Transit", move_count: 16, scrap_qty: Math.round(scrap * 0.16) },
      ],
      recent_orders: MRP_ORDERS.slice(0, 12).map((o) => ({
        production_id: Number(o.production_id),
        mo_name: String(o.mo_name),
        company_name: String(o.company_name),
        product_name: String(o.product_name),
        state: String(o.state),
        start_date: String(o.start_date),
        deadline_date: String(o.deadline_date),
        qty_planned: Number(o.qty_planned),
        qty_produced: Number(o.qty_produced),
        scrap_qty: Number(o.scrap_qty),
        is_on_time: o.is_on_time as boolean | null,
        is_outdated_bom: Boolean(o.is_outdated_bom),
        sale_line_id: o.sale_line_id as number | null,
      })),
    };
  },
  moDetail: async (productionId: number, reportingCurrency: string): Promise<MoDetailResponse> => {
    const o = MRP_ORDERS.find((x) => Number(x.production_id) === productionId) ?? MRP_ORDERS[0];
    const fx = fxRate(reportingCurrency);
    const compCost = round2(Number(o.component_cost_company) * fx);
    const woCost = round2(Number(o.wo_cost_company) * fx);
    return {
      snapshot_id: SNAPSHOT_ID,
      reporting_currency: currencyLabel(reportingCurrency),
      show_costs: true,
      order: {
        production_id: Number(o.production_id),
        mo_name: String(o.mo_name),
        company_id: Number(o.company_id),
        company_name: String(o.company_name),
        product_id: Number(o.product_id),
        product_name: String(o.product_name),
        category_name: String(o.category_name),
        sale_line_id: o.sale_line_id as number | null,
        state: String(o.state),
        is_outdated_bom: Boolean(o.is_outdated_bom),
        is_on_time: o.is_on_time as boolean | null,
        start_date: String(o.start_date),
        finish_date: o.state === "done" ? String(o.deadline_date) : null,
        deadline_date: String(o.deadline_date),
        qty_planned: Number(o.qty_planned),
        qty_produced: Number(o.qty_produced),
        duration_expected_min: 320,
        duration_real_min: 342,
        scrap_qty: Number(o.scrap_qty),
        component_cost: compCost,
        scrap_value: round2(Number(o.scrap_qty) * 52 * fx),
        wo_cost: woCost,
        extra_cost: round2(185 * fx),
      },
      linked_sale: {
        sale_line_id: 9001,
        order_id: 2026001,
        order_name: "S2026001",
        partner_id: 101,
        customer_name: CUSTOMERS[0].customer_name,
        order_date: "2026-11-28",
        order_state: "sale",
        qty_ordered: Number(o.qty_planned),
      },
      moves: [
        {
          move_id: 81001,
          product_name: "Aluminum IP67 Enclosure",
          category_name: "Enclosures",
          move_kind: "component",
          state: "done",
          is_scrap: false,
          scrap_reasons: null,
          move_date: String(o.start_date),
          qty_planned: Number(o.qty_planned),
          qty_done: Number(o.qty_planned),
          qty_done_base: Number(o.qty_planned),
          move_value_company: round2(compCost * 0.45),
        },
        {
          move_id: 81002,
          product_name: "Optical Flow Sensor Pro",
          category_name: "Sensors",
          move_kind: "scrap",
          state: "done",
          is_scrap: true,
          scrap_reasons: "Calibration Fault",
          move_date: String(o.start_date),
          qty_planned: 2,
          qty_done: 2,
          qty_done_base: 2,
          move_value_company: round2(140 * fx),
        },
      ],
      workorders: [
        {
          workorder_id: 3001,
          workcenter_name: "PCB Assembly Line 1",
          operation_name: "SMT Population",
          state: "done",
          qty_produced: Number(o.qty_produced),
          duration_expected_min: 180,
          duration_real_min: 174,
          workorder_cost_company: round2(woCost * 0.55),
        },
        {
          workorder_id: 3002,
          workcenter_name: "QA & Burn-In Rig",
          operation_name: "End-of-Line Test",
          state: o.state === "done" ? "done" : "progress",
          qty_produced: Number(o.qty_produced),
          duration_expected_min: 140,
          duration_real_min: 168,
          workorder_cost_company: round2(woCost * 0.45),
        },
      ],
    };
  },
  mrpDataGrid: async (body: Record<string, unknown>): Promise<DataGridResponse> =>
    paginateAndFilter(MRP_ORDERS, body, ["mo_name", "product_name", "category_name", "company_name"]),
  mrpMovesDataGrid: async (body: Record<string, unknown>): Promise<DataGridResponse> =>
    paginateAndFilter(MRP_MOVES, body, ["product_name", "scrap_reasons", "move_kind"]),
  exportSales: async (_body: Record<string, unknown>, format: string): Promise<void> => {
    triggerSampleDownload(SALES_ROWS, `dusense-demo-sales.${format === "csv" ? "csv" : "sample.csv"}`);
  },
  exportMrp: async (_body: Record<string, unknown>, format: string): Promise<void> => {
    triggerSampleDownload(MRP_ORDERS, `dusense-demo-mrp.${format === "csv" ? "csv" : "sample.csv"}`);
  },
  aiStatus: async (): Promise<AiStatusResponse> => ({
    provider: "demo_mock",
    privacy_mode: "local",
    model_name: "sample-governed-spec (static demo)",
    enabled: true,
    privacy_notice:
      "Static demo mode: prompts are answered locally in the browser using prebuilt sample specs. No data leaves your browser.",
  }),
  aiQuery: async (prompt: string, reportingCurrency: string): Promise<AiQueryResponse> => {
    const p = prompt.toLowerCase();
    const cur = currencyLabel(reportingCurrency);
    const fx = fxRate(reportingCurrency);
    const isMrp = p.includes("mrp") || p.includes("scrap") || p.includes("manufact") || p.includes("mo ");
    if (isMrp) {
      const rows = [
        { state: "done", qty_produced: 81100, mo_count: 922 },
        { state: "progress", qty_produced: 7050, mo_count: 141 },
        { state: "confirmed", qty_produced: 0, mo_count: 154 },
        { state: "draft", qty_produced: 0, mo_count: 63 },
      ];
      return {
        summary: "Static demo preview: 922 manufacturing orders are complete (81,100 units produced) with 91.4% on-time delivery.",
        provider: { provider: "demo_mock", privacy_mode: "local", model_name: "sample-governed-spec", enabled: true },
        snapshot_id: SNAPSHOT_ID,
        execution_ms: 4.1,
        reporting_currency: cur,
        spec: {
          model: "mrp_production",
          title: prompt.slice(0, 60) || "MRP Output by State",
          chart_type: "bar",
          metrics: ["qty_produced"],
          dimensions: ["state"],
          date_from: null,
          date_to: null,
          company_id: null,
          team_id: null,
          state: null,
          reporting_currency: cur,
          limit: 10,
        },
        compiled_sql: `SELECT state, SUM(qty_produced) AS qty_produced\nFROM fact_mrp_production\nWHERE company_id IN (1, 2)\nGROUP BY state\nORDER BY qty_produced DESC\nLIMIT 10;`,
        columns: ["state", "qty_produced", "mo_count"],
        rows,
      };
    }

    const rows = MONTHS.slice(-6).map((month, i) => ({
      order_month: month,
      confirmed_order_value: round2(18_420_000 * MONTHLY_WEIGHTS[i + 6] * fx),
    }));
    return {
      summary: `Static demo preview: Confirmed order value over the last 6 months totaled ${(rows.reduce((s, r) => s + r.confirmed_order_value, 0)).toLocaleString("en-GB")} ${cur}.`,
      provider: { provider: "demo_mock", privacy_mode: "local", model_name: "sample-governed-spec", enabled: true },
      snapshot_id: SNAPSHOT_ID,
      execution_ms: 5.2,
      reporting_currency: cur,
      spec: {
        model: "sales_order_lines",
        title: prompt.slice(0, 60) || "Confirmed Order Value (Last 6 Months)",
        chart_type: p.includes("bar") ? "bar" : "line",
        metrics: ["confirmed_order_value"],
        dimensions: ["order_month"],
        date_from: "2026-07-01",
        date_to: "2026-12-31",
        company_id: null,
        team_id: null,
        state: "sale",
        reporting_currency: cur,
        limit: 12,
      },
      compiled_sql: `SELECT strftime(order_date, '%Y-%m') AS order_month,\n       SUM(untaxed_amount_company) AS confirmed_order_value\nFROM fact_sales_order_line\nWHERE order_state = 'sale' AND company_id IN (1, 2)\nGROUP BY 1\nORDER BY 1\nLIMIT 12;`,
      columns: ["order_month", "confirmed_order_value"],
      rows,
    };
  },
  listWidgets: async (): Promise<{ widgets: SavedWidgetItem[] }> => ({ widgets: [...demoWidgets] }),
  saveWidget: async (spec: WidgetQuerySpec, isShared = false): Promise<SavedWidgetItem> => {
    const item: SavedWidgetItem = {
      id: Date.now(),
      owner_user_id: 1,
      is_owner: true,
      title: spec.title,
      chart_type: spec.chart_type,
      spec,
      is_shared: isShared,
      created_at: new Date().toISOString(),
    };
    demoWidgets = [item, ...demoWidgets];
    return item;
  },
  runWidget: async (widgetId: number, reportingCurrency: string): Promise<WidgetRunResponse> => {
    const w = demoWidgets.find((x) => x.id === widgetId) ?? demoWidgets[0];
    const resp = await demoApi.aiQuery(w.spec.model === "mrp_production" ? "mrp output" : w.title, reportingCurrency);
    return {
      id: w.id,
      title: w.title,
      spec: w.spec,
      snapshot_id: SNAPSHOT_ID,
      execution_ms: 3.1,
      reporting_currency: currencyLabel(reportingCurrency),
      compiled_sql: resp.compiled_sql,
      columns: resp.columns,
      rows: resp.rows,
    };
  },
  deleteWidget: async (widgetId: number): Promise<{ status: string }> => {
    demoWidgets = demoWidgets.filter((x) => x.id !== widgetId);
    return { status: "deleted" };
  },
  listDigests: async (): Promise<{ digests: ScheduledDigestItem[] }> => ({ digests: [...demoDigests] }),
  createDigest: async (payload: {
    name: string;
    vertical: "sales" | "mrp";
    channel: "email" | "slack";
    recipient: string;
    cron_expr: string;
  }): Promise<ScheduledDigestItem> => {
    const d: ScheduledDigestItem = {
      id: Date.now(),
      ...payload,
      reporting_currency: "GBP",
      is_active: true,
      last_sent_at: null,
      last_status: "queued (demo)",
    };
    demoDigests = [d, ...demoDigests];
    return d;
  },
  sendDigestNow: async (_id: number) => ({
    status: "sent (demo)",
    snapshot_id: SNAPSHOT_ID,
    preview: "Demo preview: digest would be delivered via SMTP / Slack webhook in a live deployment.",
  }),
  deleteDigest: async (id: number): Promise<{ status: string }> => {
    demoDigests = demoDigests.filter((x) => x.id !== id);
    return { status: "deleted" };
  },
  auditLogs: async (): Promise<{ logs: AuditLogItem[] }> => ({ logs: [...demoAudit] }),
  syncStatus: async (): Promise<SyncStatusResponse> => ({
    source_name: "odoo-main (static demo)",
    source_profile: "pg_backup_clone",
    schedule_cron: "0 2 * * *",
    guardrails: {
      max_connections: 2,
      batch_size: 50000,
      statement_timeout_s: 120,
      lock_timeout_s: 5,
      snapshot_retention: 3,
    },
    active_snapshot: {
      snapshot_id: SNAPSHOT_ID,
      published_at: "2026-12-31T02:04:12Z",
      odoo_version: "20.0-community",
      source_profile: "pg_backup_clone",
      marts_bytes: 81_539_072,
      row_counts: {
        fact_sales_order_line: 1_000_000,
        fact_mrp_production: 50_000,
        fact_stock_move: 150_000,
        dim_partner: 50_000,
        dim_product: 2_000,
      },
    },
    retained_snapshots: [SNAPSHOT_ID, "20261230T020000Z-demo00"],
    recent_jobs: [
      {
        id: 12,
        profile: "pg_backup_clone",
        status: "succeeded",
        snapshot_id: SNAPSHOT_ID,
        rows_processed: 1_252_000,
        error_message: null,
        started_at: "2026-12-31T02:00:00Z",
        finished_at: "2026-12-31T02:04:12Z",
      },
      {
        id: 11,
        profile: "pg_backup_clone",
        status: "succeeded",
        snapshot_id: "20261230T020000Z-demo00",
        rows_processed: 12_480,
        error_message: null,
        started_at: "2026-12-30T02:00:00Z",
        finished_at: "2026-12-30T02:00:48Z",
      },
    ],
  }),
  semanticCatalogs: async (): Promise<{ models: SemanticCatalogResponse[] }> => ({
    models: [
      {
        model: "sales_order_lines",
        version: 1,
        description: "Governed Odoo 20 sales order line metrics (exact DECIMAL precision).",
        permitted: true,
        metrics: {
          confirmed_order_value: { label: "Confirmed Order Value", description: "Untaxed total for confirmed sales orders (excludes cancelled).", format: "currency", owner: "Finance", grain: "sale_order_line" },
          delivered_value: { label: "Delivered Value", description: "Value basis of delivered quantities.", format: "currency", owner: "Sales Ops", grain: "sale_order_line" },
          order_count: { label: "Order Count", description: "Distinct confirmed sales orders.", format: "integer", owner: "Sales", grain: "sale_order" },
        },
        dimensions: {
          order_month: { label: "Order Month", type: "date" },
          company_name: { label: "Company", type: "string" },
          team_name: { label: "Sales Team", type: "string" },
        },
      },
      {
        model: "mrp_production",
        version: 1,
        description: "Odoo 20 manufacturing orders, delays, scrap, and work center load.",
        permitted: true,
        metrics: {
          qty_produced: { label: "Quantity Produced", description: "Actual produced units across MOs.", format: "number", owner: "Operations", grain: "mrp_production" },
          on_time_rate_pct: { label: "On-Time Rate %", description: "Percentage of completed MOs finished by deadline.", format: "percent", owner: "Operations", grain: "mrp_production" },
          scrap_qty: { label: "Scrap Quantity", description: "Scrapped units from stock_move.is_scrap.", format: "number", owner: "Quality", grain: "stock_move" },
        },
        dimensions: {
          state: { label: "MO State", type: "string" },
          company_name: { label: "Company", type: "string" },
          product_name: { label: "Product", type: "string" },
        },
      },
    ],
  }),
  rollback: async (snapshotId: string): Promise<{ status: string }> => {
    demoAudit = [
      { id: Date.now(), user_id: 1, action: "sync.rollback (demo)", resource: snapshotId, details: {}, created_at: new Date().toISOString() },
      ...demoAudit,
    ];
    return { status: "ok (demo)" };
  },
  syncNow: async (_fullRefresh = false) => ({
    status: "ok (demo)",
    rows_extracted: 12_480,
    snapshot: { snapshot_id: SNAPSHOT_ID },
  }),
};
