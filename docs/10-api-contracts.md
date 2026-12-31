# 10 — API Contracts (`/api/v1/*`)

**Version:** Release `0.2` (matches live FastAPI OpenAPI schema at `/openapi.json` and `/docs`).

---

## Authentication

All `/api/v1/*` routes except `/auth/login`, `/auth/refresh`, `/auth/logout`, and `/system/snapshot` require a valid JWT access token via either:
- HTTP-only cookie `dusense_access` (default for browser sessions)
- `Authorization: Bearer <access_token>` header (for automated/CLI clients)

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `GET /health` | Public | Liveness & active snapshot readiness (works even if Odoo is offline) |
| `POST /api/v1/auth/login` | Public (rate-limited) | Verify Argon2id credentials, set HTTP-only JWT cookies, return `access_token` + user profile |
| `POST /api/v1/auth/refresh` | Refresh cookie | Issue fresh access + refresh cookies |
| `POST /api/v1/auth/logout` | Public | Clear auth cookies |
| `GET /api/v1/auth/me` | Authenticated | Return active `Principal` with RBAC permissions and RLS scopes |

## Sales Analytics (Pinned to Single `snapshot_id`)

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/sales/filters` | `sales:read` | RLS-scoped companies, sales teams, currencies & date bounds |
| `GET /api/v1/sales/overview` | `sales:read` | KPIs (`confirmed_order_value`, `delivered_value`, `invoiced_sales`, `order_count`, `avg_order_value`, `active_customers`, `cancelled_orders`, optional `estimated_margin` if `cost:read`), PoP delta, `monthly_trend`, `by_channel`, `top_customers`, `top_products`, `missing_fx_rates` |
| `POST /api/v1/sales/query` | `sales:read` (+ metric perm) | Execute a governed `SemanticQueryRequest` against `sales.yaml` |
| `GET /api/v1/sales/customers/{partner_id}` | `sales:read` | Customer Story drill-down + `days_since_last_order` drop-off signal |
| `GET /api/v1/sales/products/{product_id}` | `sales:read` | Product Story drill-down + top customers |

## Manufacturing / MRP Analytics (Release `0.3` — Pinned to Single `snapshot_id`)

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/mrp/filters` | `mrp:read` | RLS-scoped companies, currencies & MO date bounds |
| `GET /api/v1/mrp/overview` | `mrp:read` | Core KPIs (`mo_count`, `qty_planned`, `qty_produced`, `on_time_rate_pct`, `scrap_qty`, `outdated_bom_count`, `linked_to_sale_count`) + `cost:read`-gated costing KPIs, monthly trend, status breakdown, work center durations, scrap by reason, recent MOs |
| `POST /api/v1/mrp/query` | `mrp:read` (+ metric perm) | Execute a governed `SemanticQuerySpec` against `manufacturing.yaml` |
| `GET /api/v1/mrp/orders/{production_id}` | `mrp:read` | MO Detail Story, optional Sales Order link (`sales:read` + `sale_line_id`), component/scrap moves, and work orders |
| `POST /api/v1/datagrid/mrp` | `mrp:read` | Server-side search/filter/sort/paginate over `fact_mrp_production` (strips cost cols unless `cost:read`) |
| `POST /api/v1/datagrid/mrp-moves` | `mrp:read` | Component & scrap moves DataGrid (`only_scrap`, scrap reasons from `stock_scrap_reason_tag`) |
| `POST /api/v1/exports/mrp` | `export:run` + `mrp:read` | Stream `csv`, `parquet` (ZSTD), **`xlsx`**, or **`pdf`** pinned to `snapshot_id`, audited in `audit_logs` |

## DataGrid & Exports (Sales — Shared RLS Compiler)

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `POST /api/v1/datagrid/sales` | `sales:read` | Server-side search, filter, sort, paginate over `fact_sales_order_line` (strips `margin_txn`/`purchase_price_txn` unless `cost:read`) |
| `POST /api/v1/exports/sales` | `export:run` + `sales:read` | Stream `csv`, `parquet` (ZSTD), **`xlsx`**, or **`pdf`** pinned to `snapshot_id`, audited in `audit_logs` |

## Ask DuSense AI & Saved Widgets (Release `0.4`)

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/ai/status` | Authenticated | Provider mode, privacy badge (`local` / `approved_external` / `disabled`), model name — never exposes API key |
| `POST /api/v1/ai/query` | `ai:use` | Catalog-only prompt → strict `WidgetQuerySpec` → RLS-enforced DuckDB → grounded summary + `compiled_sql` + chart data (`503` when disabled) |
| `GET /api/v1/dashboards/widgets` | Authenticated | List user's pinned widgets and shared widgets |
| `POST /api/v1/dashboards/widgets` | `dashboard:manage` | Validate & save declarative `WidgetQuerySpec` (no raw SQL/JS) |
| `POST /api/v1/dashboards/widgets/{id}/run` | Authenticated | Re-execute saved widget strictly under the **viewer's own RBAC/RLS** |
| `DELETE /api/v1/dashboards/widgets/{id}` | Owner / `admin:users` | Remove pinned widget |

## Scheduled Digests & Audit Logs (Release `0.5`)

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/digests` | Authenticated | List owner's digests (all if `admin:users`); masks Slack webhook URLs |
| `POST /api/v1/digests` | `export:run` + vertical perm | Create scheduled SMTP email or Slack webhook KPI digest |
| `POST /api/v1/digests/{id}/send-now` | `export:run` + owner/`admin:users` | Render KPI summary under owner's RLS & deliver immediately (audited) |
| `DELETE /api/v1/digests/{id}` | Owner / `admin:users` | Delete scheduled digest |
| `GET /api/v1/system/audit-logs` | `admin:users` | Return recent login, export, rollback, and digest audit events |

## System & Governance

| Method & Path | Permission | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/system/snapshot` | Public | Active snapshot manifest & retained snapshot IDs |
| `GET /api/v1/system/semantic-catalog` | Authenticated | Permission-filtered metrics & dimensions |
| `GET /api/v1/system/sync-status` | Authenticated | Guardrails, active/retained snapshots, recent `sync_jobs` |
| `GET /api/v1/system/compatibility` | `admin:sync` | Odoo 20 Community compatibility report |
| `POST /api/v1/system/rollback/{snapshot_id}` | `admin:sync` | Atomic rollback of `active.json` (audited) |
