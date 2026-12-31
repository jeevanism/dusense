# 11 — UI/UX Specification (Release `0.2`)

## Navigation & Shell
- **Left dark sidebar (`slate-950`):**
  - Branding: **DuSense** — *Make sense of your Odoo data.*
  - `Sales Analytics` (covers Executive Overview + Customer Story + Product Story drill-downs)
  - `Sales DataGrid` (virtualized server-side explorer + CSV/Parquet export)
  - `Sync & System` (guardrails, retained snapshots, rollback, governed metric catalog)
  - Footer: Active user name, role, standalone **Sign out** button.
- **Global Top Filter Bar** (shown on Sales & DataGrid views):
  - Company selector (RLS-scoped)
  - Sales Team selector (RLS-scoped)
  - Reporting Currency selector (`Company native` or any active currency via `ASOF JOIN`)
  - Date range pickers (`date_from` to `date_to`).

## Pages Implemented in `0.2`
1. **Login Page:** Clean standalone email/password card (`CONNECT → SENSE → UNDERSTAND → ACT`) noting independence from Odoo uptime.
2. **Sales Executive Overview:** 6–7 KPI cards (`Estimated Margin` shown only with `cost:read`), PoP delta indicator, missing-FX warning banner, Apache ECharts Monthly Trend (Confirmed Order Value vs. Invoiced Sales), Sales Channel Mix horizontal bar chart, clickable Top 10 Customers & Top 10 Products tables, snapshot ID & execution latency (`ms`).
3. **Customer Story:** Back link, country & last order date, amber staleness badge if `> 60 days` since last order, 4 KPI cards, monthly bar chart, clickable Top Products Purchased, Recent Order Lines table.
4. **Product Story:** SKU + Odoo 20 reconstructed category path (`All / ...`), 4 KPI cards, monthly line/area chart, clickable Top Customers table.
5. **Sales DataGrid Explorer:** Search input, order state dropdown, sortable headers, **TanStack Table v8 + TanStack Virtual** smooth scrolling over server-side DuckDB slices, Prev/Next pagination, query latency display, CSV & Parquet export buttons (shown only with `export:run`).
6. **Manufacturing Overview (`0.3`):** Core KPI strip (`MOs`, `Units Produced`, `On-Time %`, `Scrap Qty`, `Outdated BoMs`), `cost:read`-gated Advanced Costing strip (`Material Cost`, `Work Order Cost`, `Scrap Value`, `Est. Unit Mfg Cost`), Apache ECharts Monthly Output vs. Scrap, MO Status donut, Work Center Expected vs. Real Duration, Top Scrap Reasons, clickable Recent MOs.
7. **MO Detail Story (`0.3`):** Header flags (`Outdated BoM`, clickable `SO` traceability link when permitted), KPIs, Component & Scrap Moves (with reason tags), Work Orders table.
8. **Manufacturing DataGrid (`0.3`):** Tabbed toggle between **Manufacturing Orders** and **Component & Scrap Moves**, virtualized TanStack Table, `Outdated BoM only` / `Scrap moves only` filters, CSV/Parquet export.
9. **Ask DuSense (`0.4`):** Privacy banner (`Local AI` / `Approved External` / `Disabled`), starter prompt chips, live dynamic ECharts (`bar`/`line`/`area`/`pie`/`kpi`/`table`), expandable **View Spec & SQL** inspector, and **Pin to Dashboard**.
10. **Saved Widgets (`0.4`):** Grid of pinned declarative widgets re-executed live through the viewer's own RBAC/RLS with global Reporting Currency override and delete button.
11. **Sync & System:** Source protection guardrails, retained snapshot list with one-click Rollback (`admin:sync`), `marts.duckdb` size, and permission-filtered **Sales + Manufacturing** Semantic Metric Catalogs.
