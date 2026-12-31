# 01 — Product Requirements Document (PRD)

**DuSense** — *Make sense of your Odoo data.*  
`CONNECT → SENSE → UNDERSTAND → ACT`

## 1. Vision & Positioning

**DuSense** is an open-source, self-hosted business intelligence and analytics platform for **Odoo 20 Community Edition**, transforming operational ERP data into interactive dashboards, high-performance data grids, business reports and privacy-first AI-assisted insights.

*Odoo runs the business. DuSense analyses the business.*

Odoo is strong at operational ERP reporting (live views, pivots, operational checks). DuSense does not replace Odoo — it provides an **independent analytical layer** designed for deeper, faster, historical, and cross-module business analysis while ensuring:
1. **Zero dashboard-generated analytical queries against production Odoo**, with controlled and configurable ingestion workloads.
2. **Speed & usability at scale:** Sub-second filtering, grouping, sorting, and virtualized scrolling over large datasets outside PostgreSQL OLTP.
3. **Upgrade & lifecycle independence:** Dashboards, semantic metric definitions, and historical Parquet snapshots live inside DuSense rather than inside ERP customizations.
4. **Standalone resilience & privacy:** Keeps working when Odoo is offline, enforces deny-by-default RBAC/RLS, and supports local/self-hosted LLMs only.

### Non-Goals (v1.0)
- Not a multi-tenant commercial SaaS platform.
- **Strictly read-only** with respect to Odoo (no write-back).
- **Odoo 20 Community Edition only** (no v16–19 backward compatibility; no Enterprise-exclusive modules).
- No statutory P&L, balance sheet, cash-flow statement, or full accounting consolidation (intercompany eliminations) in v1.0.
- No real-time CDC/Kafka streaming in v1.0.
- No unconstrained, raw LLM text-to-SQL against raw normalized Odoo tables.

---

## 2. Hosting & Connectivity Scope

| Scope | Odoo Hosting Target | Connectivity Strategy | Status |
| :--- | :--- | :--- | :--- |
| **Open-Source (`v1.x`)** | **Self-hosted / AWS-hosted Odoo 20 Community** | Controlled PostgreSQL read-only access (Profile A: Streaming Read Replica recommended; Profile B: Existing Backup/Snapshot Clone; Profile C: Direct Off-Peak Read-Only Extract) | **In Scope** |
| **Out of Open-Source Scope** | **Odoo.sh / Odoo Online (Enterprise hosting)** | Not planned for the Community open-source release (may be considered as a paid/commercial extension for Enterprise customers in the future) | **Excluded** |

> All ingestion modes implement the same `SourceConnector` interface so custom or commercial connectors can plug into the identical Parquet + DuckDB pipeline without changing FastAPI or React.

---

## 3. Target Users & Personas

| Persona | Primary Needs | Typical Scope / Permissions |
| :--- | :--- | :--- |
| **CEO / Managing Director** | Executive overview, sales growth, customer/product story, manufacturing output & on-time performance, multi-company view | All companies, Sales + Manufacturing |
| **CFO / Finance Controller** | Confirmed order value vs. delivered vs. invoiced distinction, multi-currency management reporting, cost visibility, exportable board packs | All companies, Sales + Manufacturing + Cost/Margin columns |
| **Sales Head / Channel Manager** | Order value, channel/team/region trends, customer drop-off analysis, fast order-line DataGrid | Restricted to assigned company / sales team |
| **Plant Head / Production Manager** | MO status, planned vs. actual output, delays, component consumption moves, work center duration, scrap analysis | Restricted to assigned company / warehouse / work centers |
| **Odoo Developer / Admin** | Guided Setup Wizard, Odoo 20 compatibility check, sync job monitoring, rollback, RBAC, LLM config, reproducible benchmarks | Admin console + sync logs + compatibility inspector |

---

## 4. Product Experience: Core Workflows

### 4.1 Guided Setup, Compatibility Check & Sync Monitor
- **Connect Odoo wizard:** Select source profile (Read Replica / Backup Clone / Direct PG), enter credentials, configure source guardrails (`max_connections=2`, `batch_size=50,000`, `statement_timeout=120s`, `02:00` daily schedule).
- **Odoo 20 Compatibility Check:** Inspects source DB version, installed Community modules, available tables/columns, optional addons (e.g., `sale_margin`), and clearly displays enabled vs. disabled analytics capabilities.
- **Sync Monitor:** Live status, active snapshot ID, last successful sync timestamp, duration, rows processed, schema changes detected, recent job history, manual trigger, and one-click snapshot rollback.

### 4.2 Sales Analytics (`0.2`)
> **Metric Precision:** Never conflate `confirmed_order_value` with `invoiced_sales` or `recognised_revenue`. Every metric carries an explicit business definition in the semantic layer.

- **Starter KPIs:** Confirmed Order Value (untaxed, excl. cancelled), Order Count, Average Order Value (AOV), Active Customers, Delivered Value (qty delivered basis), Discount Impact, Quotation-to-Order Conversion Rate, Cancellation Rate. *(Invoiced Sales added once invoice tables are enabled/verified in scope.)*
- **Dimensions:** Date (day/week/month/quarter/year), Company, Currency (transaction, company, reporting), Sales Team/Channel, Salesperson, Customer / Country / Category, Product / Variant / Category, Order State, Invoice Status.
- **Views:**
  - Executive Sales Dashboard (trends, period-over-period comparisons, channel mix, top products & customers).
  - **Customer Story & Product Story Drill-Downs:** Clicking a customer or product opens a dedicated breakdown (12-month trend, growth, order history, top products/customers, drop-off / last-order signal).
  - **High-Performance Sales Order Lines DataGrid:** Server-side filtering, multi-sort, grouping, column picker, virtualized scrolling, CSV/Parquet/Excel export.

### 4.3 Manufacturing / MRP Analytics (`0.3`)
Split into **Core** (ships first) and **Advanced** (enabled after reconciliation tests pass):

| Manufacturing Core (`0.3a`) | Manufacturing Advanced (`0.3b`) |
| :--- | :--- |
| MO counts and statuses | Historical BOM revision variance |
| Planned vs. actual produced quantity | Accurate unit manufacturing cost |
| Production completion trends | Material valuation variance (`stock_move.value`) |
| Schedule adherence / production delays | Work center efficiency & capacity utilization |
| Component consumption moves (done/scrap qty) | Complex scrap & rework costing |
| Work order planned vs. real duration | Multi-level BOM costing |

- **Views:** Manufacturing Operations Dashboard + **Manufacturing Orders & Component Moves DataGrid** (drill from MO → component moves & work orders).

### 4.4 Multi-Company & Multi-Currency Management Reporting (`0.3`)
- Described accurately as **multi-company management reporting** (not statutory financial consolidation — no intercompany eliminations in v1.0).
- Every financial fact stores `txn_currency_id`, `company_currency_id`, and **`DECIMAL`** amounts in both original and company currency.
- Optional **reporting currency** selector converts via date-effective `res_currency_rate` lookups with explicit missing-rate warnings.
- Single-company installs operate seamlessly with zero extra setup.

---

## 5. AI Chatbot Requirements (`0.4`)

1. **Ad-hoc Q&A with visuals:** Natural language question → governed query spec → concise grounded explanation + chart/table + expandable **"View Compiled Spec & SQL"** drawer.
2. **Customize open dashboard:** Patch active date range, grouping, currency, or filters via conversation.
3. **Create, edit & pin widgets:** Save declarative JSON widget specs onto personal or shared dashboards.
4. **Strict privacy / LLM policy:** Supports **local/self-hosted LLMs** (Ollama, vLLM, llama.cpp) or **company-approved OpenAI-compatible gateways** only. **100% functional with AI disabled.**
5. **Note on user prompts:** Prompts themselves can contain sensitive text typed by users (e.g., customer names); admin settings explicitly distinguish **Local AI (stays on infrastructure)** vs. **Approved External Gateway**.

---

## 6. Exports, Scheduling, Auth & RBAC

- **Exports (`0.2` CSV/Parquet; `0.5` XLSX/PDF):** All exports use the **exact same semantic layer + RBAC/RLS rules** and pin to a specific `snapshot_id`.
- **Scheduled Digests (`0.5`):** Cron-based email (SMTP) and Slack webhook digests delivering KPI summaries and attachments.
- **Standalone Auth (`0.2`):** Email + Argon2id password hashing, JWT/HTTP-only cookies with refresh rotation, login rate limits, optional OIDC/SSO hook. **Works even when Odoo is offline.**
- **RBAC + RLS (`0.2`):**
  - Permissions: `sales:read`, `mrp:read`, `cost:read`, `export:run`, `ai:use`, `dashboard:manage`, `admin:sync`, `admin:users`, `admin:llm`.
  - Row-level scopes: `allowed_company_ids`, `allowed_sales_team_ids`, `allowed_warehouse_ids`, `allowed_workcenter_ids`.
  - **Deny-by-default.** Odoo's native record rules do **not** automatically carry over to DuSense.

---

## 7. Performance Targets (Untested — To Be Benchmarked)

> All figures below are **engineering targets**, not measured benchmark results. Verified results will be published from the reproducible `benchmark.py` suite.

| Dataset (Fact Rows) | Concurrent Users | Dashboard p95 Target | DataGrid Slice p95 Target | Status |
| :--- | :--- | :--- | :--- | :--- |
| 100,000 | 1 | `< 250 ms` | `< 300 ms` | Not tested |
| 1,000,000 | 1 | `< 250 ms` | `< 500 ms` | Not tested |
| 1,000,000 | 10 | `< 500 ms` | `< 750 ms` | Not tested |
| 10,000,000 | 10 | `< 1,000 ms` | `< 1,000 ms` | Not tested |
| 50,000,000 | 20 | `< 2,000 ms` | `< 1,500 ms` | Not tested |
| 100,000,000 | 50 | Establish via testing | Establish via testing | Not tested |

Each published benchmark records: hardware (CPU/RAM/SSD), memory limit, cold vs. warm cache, Parquet/DuckDB snapshot size, and query complexity.
