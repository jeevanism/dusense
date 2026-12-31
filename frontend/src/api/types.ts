export interface UserPrincipal {
  user_id: number;
  email: string;
  full_name: string;
  role_name: string;
  permissions: string[];
  allowed_company_ids: number[] | null;
  allowed_sales_team_ids: number[] | null;
}

export interface SalesFiltersState {
  companyId: number | null;
  teamId: number | null;
  reportingCurrency: string;
  dateFrom: string;
  dateTo: string;
}

export interface FiltersResponse {
  snapshot_id: string;
  companies: Array<{ company_id: number; company_name: string; company_currency_code: string }>;
  teams: Array<{ team_id: number; team_name: string }>;
  currencies: Array<{ code: string; symbol: string }>;
  date_bounds: { min: string | null; max: string | null };
}

export interface SalesOverviewResponse {
  snapshot_id: string;
  execution_ms: number;
  reporting_currency: string;
  show_margin: boolean;
  previous_period_delta_pct: number | null;
  kpis: {
    confirmed_order_value: number;
    delivered_value: number;
    invoiced_sales: number;
    order_count: number;
    avg_order_value: number;
    active_customers: number;
    cancelled_orders: number;
    estimated_margin: number | null;
    missing_fx_rates: number;
  };
  monthly_trend: Array<{
    month: string;
    confirmed_order_value: number;
    invoiced_sales: number;
    order_count: number;
  }>;
  by_channel: Array<{
    team_id: number;
    team_name: string;
    confirmed_order_value: number;
    order_count: number;
  }>;
  top_customers: Array<{
    partner_id: number;
    customer_name: string;
    country_code: string;
    confirmed_order_value: number;
    order_count: number;
    last_order_date: string | null;
  }>;
  top_products: Array<{
    product_id: number;
    sku: string;
    product_name: string;
    category_name: string;
    confirmed_order_value: number;
    qty_ordered: number;
  }>;
}

export interface CustomerStoryResponse {
  snapshot_id: string;
  partner_id: number;
  reporting_currency: string;
  days_since_last_order: number | null;
  summary: {
    customer_name: string;
    country_code: string;
    confirmed_order_value: number;
    invoiced_sales: number;
    order_count: number;
    avg_order_value: number;
    last_order_date: string | null;
  };
  monthly_trend: Array<{ month: string; confirmed_order_value: number; order_count: number }>;
  top_products: Array<{
    product_id: number;
    sku: string;
    product_name: string;
    category_name: string;
    confirmed_order_value: number;
    qty_ordered: number;
  }>;
  recent_lines: Array<{
    sale_line_id: number;
    order_name: string;
    order_date: string;
    order_state: string;
    product_name: string;
    qty_ordered: number;
    amount: number;
  }>;
}

export interface ProductStoryResponse {
  snapshot_id: string;
  product_id: number;
  reporting_currency: string;
  summary: {
    product_name: string;
    sku: string;
    category_path: string;
    confirmed_order_value: number;
    qty_ordered: number;
    order_count: number;
    customer_count: number;
  };
  monthly_trend: Array<{ month: string; confirmed_order_value: number; qty_ordered: number }>;
  top_customers: Array<{
    partner_id: number;
    customer_name: string;
    country_code: string;
    confirmed_order_value: number;
    qty_ordered: number;
  }>;
}

export interface DataGridResponse {
  snapshot_id: string;
  execution_ms: number;
  total_rows: number;
  limit: number;
  offset: number;
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export interface ScheduledDigestItem {
  id: number;
  name: string;
  vertical: "sales" | "mrp";
  channel: "email" | "slack";
  recipient: string;
  cron_expr: string;
  reporting_currency: string | null;
  is_active: boolean;
  last_sent_at: string | null;
  last_status: string | null;
}

export interface AuditLogItem {
  id: number;
  user_id: number | null;
  action: string;
  resource: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface SyncStatusResponse {
  source_name: string;
  source_profile: string;
  schedule_cron: string;
  guardrails: Record<string, string | number>;
  active_snapshot: {
    snapshot_id: string;
    published_at: string;
    odoo_version: string;
    source_profile: string;
    marts_bytes: number;
    row_counts: Record<string, number>;
  } | null;
  retained_snapshots: string[];
  recent_jobs: Array<{
    id: number;
    profile: string;
    status: string;
    snapshot_id: string | null;
    rows_processed: number;
    error_message: string | null;
    started_at: string | null;
    finished_at: string | null;
  }>;
}

export interface SemanticCatalogResponse {
  model: string;
  version: number;
  description: string;
  permitted: boolean;
  metrics: Record<
    string,
    { label: string; description: string; format: string; owner: string; grain: string }
  >;
  dimensions: Record<string, { label: string; type: string }>;
}

export interface MrpOverviewResponse {
  snapshot_id: string;
  execution_ms: number;
  reporting_currency: string;
  show_costs: boolean;
  kpis: {
    mo_count: number;
    qty_planned: number;
    qty_produced: number;
    on_time_rate_pct: number;
    scrap_qty: number;
    outdated_bom_count: number;
    linked_to_sale_count: number;
    missing_fx_rates: number;
    component_cost: number | null;
    scrap_value: number | null;
    wo_cost: number | null;
    unit_mfg_cost: number | null;
  };
  monthly_trend: Array<{
    month: string;
    mo_count: number;
    qty_produced: number;
    scrap_qty: number;
  }>;
  by_state: Array<{ state: string; mo_count: number; qty_produced: number }>;
  workcenter_load: Array<{
    workcenter_name: string;
    workorder_count: number;
    expected_min: number;
    real_min: number;
  }>;
  scrap_by_reason: Array<{ reason: string; move_count: number; scrap_qty: number }>;
  recent_orders: Array<{
    production_id: number;
    mo_name: string;
    company_name: string;
    product_name: string;
    state: string;
    start_date: string;
    deadline_date: string | null;
    qty_planned: number;
    qty_produced: number;
    scrap_qty: number;
    is_on_time: boolean | null;
    is_outdated_bom: boolean;
    sale_line_id: number | null;
  }>;
}

export interface WidgetQuerySpec {
  model: "sales_order_lines" | "mrp_production";
  title: string;
  chart_type: "bar" | "line" | "area" | "pie" | "table" | "kpi";
  metrics: string[];
  dimensions: string[];
  date_from: string | null;
  date_to: string | null;
  company_id: number | null;
  team_id: number | null;
  state: string | null;
  reporting_currency: string | null;
  limit: number;
}

export interface AiStatusResponse {
  provider: string;
  privacy_mode: "disabled" | "local" | "approved_external";
  model_name: string;
  enabled: boolean;
  privacy_notice: string;
}

export interface AiQueryResponse {
  summary: string;
  provider: { provider: string; privacy_mode: string; model_name: string; enabled: boolean };
  spec: WidgetQuerySpec;
  snapshot_id: string;
  execution_ms: number;
  reporting_currency: string;
  compiled_sql: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export interface SavedWidgetItem {
  id: number;
  owner_user_id: number;
  is_owner: boolean;
  title: string;
  chart_type: string;
  spec: WidgetQuerySpec;
  is_shared: boolean;
  created_at: string;
}

export interface WidgetRunResponse {
  id: number;
  title: string;
  spec: WidgetQuerySpec;
  snapshot_id: string;
  execution_ms: number;
  reporting_currency: string;
  compiled_sql: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export interface MoDetailResponse {
  snapshot_id: string;
  reporting_currency: string;
  show_costs: boolean;
  order: {
    production_id: number;
    mo_name: string;
    company_id: number;
    company_name: string;
    product_id: number;
    product_name: string;
    category_name: string;
    sale_line_id: number | null;
    state: string;
    is_outdated_bom: boolean;
    is_on_time: boolean | null;
    start_date: string;
    finish_date: string | null;
    deadline_date: string | null;
    qty_planned: number;
    qty_produced: number;
    duration_expected_min: number;
    duration_real_min: number;
    scrap_qty: number;
    component_cost: number | null;
    scrap_value: number | null;
    wo_cost: number | null;
    extra_cost: number | null;
  };
  linked_sale: {
    sale_line_id: number;
    order_id: number;
    order_name: string;
    partner_id: number;
    customer_name: string;
    order_date: string;
    order_state: string;
    qty_ordered: number;
  } | null;
  moves: Array<{
    move_id: number;
    product_name: string;
    category_name: string;
    move_kind: string;
    state: string;
    is_scrap: boolean;
    scrap_reasons: string | null;
    move_date: string;
    qty_planned: number;
    qty_done: number;
    qty_done_base: number;
    move_value_company: number | null;
  }>;
  workorders: Array<{
    workorder_id: number;
    workcenter_name: string;
    operation_name: string;
    state: string;
    qty_produced: number;
    duration_expected_min: number;
    duration_real_min: number;
    workorder_cost_company: number | null;
  }>;
}
