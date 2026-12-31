# 04 — Odoo 20 Community Data Model & Star Schema

> [!NOTE]
> **Schema Verification Status: ✅ Verified against real Odoo 20 Community dump.**  
> Verified on `2026-12-28` against local `odoo-20/odoo_schema.sql` (PostgreSQL 19.0 dump, **571 tables**, reference instance: `http://localhost:8020`).  
> Optional addon columns (e.g., `sale_margin` fields) are still handled via runtime `schema_inspector.py` checks so minimal Odoo 20 Community installs work seamlessly.

---

## 1. Verified Odoo 20 Community Schema Findings

### 1.1 Removed Legacy Tables (Confirmed `MISSING`)
| Legacy Table | Status in Odoo 20 | Replacement in `odoo_schema.sql` |
| :--- | :--- | :--- |
| `stock_valuation_layer` | **MISSING** | Valuation lives directly on **`stock_move`** (`value numeric`, `price_unit double precision`, `is_in`, `is_out`, `is_dropship`, `cost_share numeric`, `to_refund`, `account_move_id`) |
| `stock_scrap` | **MISSING** | Scrap lives directly on **`stock_move`** (`is_scrap boolean`, `should_replenish_scrapped boolean`) + **`stock_move_stock_scrap_reason_tag_rel`** + **`stock_scrap_reason_tag`** (`name jsonb`) |
| `uom_category` | **MISSING** | Conversion lives directly on **`uom_uom`** (`relative_uom_id integer`, `relative_factor numeric NOT NULL`, `factor numeric`, `parent_path character varying`) |
| `ir_property` | **MISSING** | Company-dependent properties are **`jsonb`** directly on model tables (e.g., `product_product.standard_price jsonb`, `product_template.sale_delay jsonb`, `res_users.property_warehouse_id jsonb`) |
| `ir_translation` | **MISSING** | Translated fields are **`jsonb`** directly on model tables (see exact table below) |

### 1.2 Exact UoM Foreign Key Names *(Important: NOT Uniform!)*
Inspecting the real dump caught a critical naming difference:

| Table | Verified UoM FK Column | Type |
| :--- | :--- | :--- |
| **`sale_order_line`** | **`product_uom_id`** *(NOT `uom_id`!)* | `integer` |
| `stock_move` | `uom_id` | `integer NOT NULL` |
| `mrp_production` | `uom_id` | `integer NOT NULL` |
| `mrp_bom` | `uom_id` | `integer NOT NULL` |
| `mrp_bom_line` | `uom_id` | `integer NOT NULL` |
| `product_template` | `uom_id` | `integer NOT NULL` |

### 1.3 Verified `jsonb` vs. `varchar` Name Columns
Do **not** blindly apply JSON extraction to every `name` column:
- **`jsonb` (translated):** `product_template.name`, `product_category.name`, `crm_team.name`, `uom_uom.name`, `res_country.name`, `stock_scrap_reason_tag.name`
- **`character varying` (plain text):** `res_company.name`, `res_partner.name`, `mrp_workcenter.name`, `res_currency.name`, `stock_location.name`, `stock_warehouse.name`, `sale_order.name`, `mrp_production.name`, `mrp_workorder.name`

Flatten `jsonb` translated fields during Silver transform:
`COALESCE(col->>preferred_lang, col->>'en_US', first_value_in_json)`

### 1.4 Additional Verified Nuances
- **`product_category` has NO `complete_name` column.** Only `id`, `name jsonb`, `parent_id`, `parent_path`, `company_id`. Reconstruct hierarchical category paths from `parent_path` + `name` during Silver transform.
- **Non-product sales lines:** `sale_order_line.product_id` is nullable (`integer`, no `NOT NULL`). `display_type` distinguishes sections/notes; `is_downpayment` and `is_expense` flag special lines. Always `LEFT JOIN` `product_product`.
- **Direct order currency:** `sale_order.currency_id` and `sale_order.currency_rate numeric` exist directly on `sale_order`.
- **Timezone source:** `res_company.tz character varying` is available natively for UTC → company timezone display conversion.
- **Mixed numeric types:** Several cost/duration/qty columns are `double precision` while money/totals are `numeric` (e.g., `mrp_production.product_uom_qty`, `mrp_production.duration`, `mrp_production.extra_cost`, `mrp_workorder.cost`, `mrp_workcenter.costs_hour`, `stock_move.price_unit`, `sale_order_line.price_tax`). Cast monetary values explicitly to **`DECIMAL(18, 4)`** in Silver/Gold.
- **Direct MO ↔ Sales Order Line link:** `mrp_production.sale_line_id integer` exists natively — enables order-to-production traceability!
- **Optional addon columns detected in dump:** `sale_order.{margin, margin_percent}` and `sale_order_line.{margin, purchase_price, margin_percent}` (from `sale_margin`). Mark **optional** in `odoo/versions/v20/mappings.yaml`.
- **Verified `mrp_workcenter` / OEE support:** `mrp_workcenter.oee_target`, `time_efficiency`, `time_start`, `time_stop`, `costs_hour`, plus **`mrp_workcenter_productivity`** (`workcenter_id`, `workorder_id`, `loss_id`, `date_start`, `date_end`, `duration`) are present for `0.3b` Advanced analytics!

### 1.5 Compatibility Module Layout
```text
backend/dusense/odoo/
├── schema_inspector.py      # Runtime information_schema + module checks
├── capabilities.py          # Computes enabled vs disabled feature flags
└── versions/
    └── v20/
        ├── mappings.yaml    # Verified explicit column allow-lists per table
        ├── sales.py
        ├── manufacturing.py
        ├── inventory.py
        └── currency.py
```

---

## 2. Verified Column Allow-Lists (v1: Sales + Manufacturing)

> **Never run `SELECT *`.** Explicitly **excluded** sensitive columns verified in `odoo_schema.sql`:
> - `sale_order.access_token`, `sale_order.signed_by`
> - `res_users.password`, `res_users.totp_secret`, `res_users.totp_last_counter`, `res_users.login`, `res_users.signature`
> - `res_partner.{email, phone, vat, street, street2, email_normalized, phone_sanitized}` (excluded by default; opt-in only if business requires)

### Dimensions / Master Data
- **`res_company`**: `id`, `name`, `partner_id`, `currency_id`, `parent_id`, `parent_path`, `tz`, `active`, `write_date`
- **`res_currency`**: `id`, `name`, `symbol`, `iso_numeric`, `decimal_places`, `rounding`, `position`, `active`, `write_date`
- **`res_currency_rate`**: `id`, `currency_id`, `company_id`, `name` *(rate date)*, `rate`, `write_date`
- **`res_country`**: `id`, `code`, `name` *(jsonb)*, `currency_id`, `write_date`
- **`res_partner`**: `id`, `company_id`, `name`, `complete_name`, `commercial_partner_id`, `parent_id`, `user_id`, `country_id`, `state_id`, `city`, `is_company`, `customer_rank`, `supplier_rank`, `active`, `write_date`
- **`res_users`**: `id`, `company_id`, `partner_id`, `sale_team_id`, `active`, `write_date`
- **`crm_team`**: `id`, `name` *(jsonb)*, `company_id`, `user_id`, `active`, `write_date`
- **`uom_uom`**: `id`, `name` *(jsonb)*, `relative_uom_id`, `relative_factor`, `factor`, `parent_path`, `active`, `write_date`
- **`product_category`**: `id`, `name` *(jsonb)*, `parent_id`, `parent_path`, `company_id`, `write_date`
- **`product_template`**: `id`, `name` *(jsonb)*, `categ_id`, `uom_id`, `company_id`, `type`, `default_code`, `barcode`, `list_price`, `is_storable`, `sale_ok`, `purchase_ok`, `tracking`, `active`, `write_date`
- **`product_product`**: `id`, `product_tmpl_id`, `default_code`, `barcode`, `standard_price` *(jsonb, company-dependent)*, `lst_price`, `weight`, `volume`, `active`, `write_date`
- **`stock_warehouse`**: `id`, `company_id`, `name`, `code`, `lot_stock_id`, `active`, `write_date`
- **`stock_location`**: `id`, `location_id`, `company_id`, `warehouse_id`, `name`, `complete_name`, `usage`, `parent_path`, `active`, `write_date`
- **`stock_scrap_reason_tag`**: `id`, `name` *(jsonb)*, `sequence`, `write_date`
- **`mrp_workcenter`**: `id`, `company_id`, `name`, `code`, `working_state`, `time_efficiency`, `costs_hour`, `time_start`, `time_stop`, `oee_target`, `active`, `write_date`
- **`mrp_bom`** *(0.3b)*: `id`, `product_tmpl_id`, `product_id`, `uom_id`, `company_id`, `code`, `type`, `product_qty`, `extra_cost`, `active`, `write_date`
- **`mrp_bom_line`** *(0.3b)*: `id`, `bom_id`, `product_id`, `product_tmpl_id`, `company_id`, `uom_id`, `operation_id`, `product_qty`, `write_date`

### Transactional Facts
- **`sale_order`**: `id`, `name`, `company_id`, `partner_id`, `currency_id`, `currency_rate`, `pricelist_id`, `user_id`, `team_id`, `warehouse_id`, `state`, `invoice_status`, `delivery_status`, `date_order`, `commitment_date`, `effective_date`, `validity_date`, `amount_untaxed`, `amount_tax`, `amount_total`, `amount_unpaid`, `origin`, `client_order_ref`, `campaign_id`, `source_id`, `medium_id`, `locked`, `create_date`, `write_date` *(optional: `margin`, `margin_percent`)*
- **`sale_order_line`**: `id`, `order_id`, `company_id`, `currency_id`, `order_partner_id`, `salesman_id`, `product_id`, `product_uom_id`, `warehouse_id`, `state`, `display_type`, `invoice_status`, `qty_delivered_method`, `product_uom_qty`, `qty_delivered`, `qty_invoiced`, `qty_to_invoice`, `price_unit`, `discount`, `price_subtotal`, `price_tax`, `price_total`, `untaxed_amount_invoiced`, `untaxed_amount_to_invoice`, `is_downpayment`, `is_expense`, `is_optional`, `section_qty`, `create_date`, `write_date` *(optional: `margin`, `purchase_price`, `margin_percent`)*
- **`mrp_production`**: `id`, `name`, `company_id`, `product_id`, `uom_id`, `bom_id`, `sale_line_id`, `user_id`, `location_src_id`, `location_dest_id`, `state`, `reservation_state`, `priority`, `origin`, `product_qty`, `qty_producing`, `is_outdated_bom`, `date_deadline`, `date_start`, `date_finished`, `duration_expected`, `duration`, `extra_cost`, `create_date`, `write_date`
- **`mrp_workorder`**: `id`, `name`, `workcenter_id`, `production_id`, `operation_id`, `state`, `qty_produced`, `qty_reported_from_previous_wo`, `duration_expected`, `duration`, `duration_unit`, `costs_hour`, `cost`, `date_start`, `date_finished`, `production_date`, `create_date`, `write_date`
- **`mrp_workcenter_productivity`** *(0.3b)*: `id`, `workcenter_id`, `company_id`, `workorder_id`, `loss_id`, `date_start`, `date_end`, `duration`, `write_date`
- **`stock_move`**: `id`, `product_id`, `company_id`, `warehouse_id`, `uom_id`, `location_id`, `location_dest_id`, `picking_id`, `production_id`, `raw_material_production_id`, `workorder_id`, `bom_line_id`, `byproduct_id`, `sale_line_id`, `unbuild_id`, `consume_unbuild_id`, `origin_returned_move_id`, `state`, `origin`, `reference`, `product_qty`, `product_uom_qty`, `quantity`, `quantity_product_uom`, `picked`, `is_scrap`, `is_inventory`, `additional`, `should_replenish_scrapped`, `is_in`, `is_out`, `is_dropship`, `to_refund`, `price_unit`, `cost_share`, `value`, `date`, `date_deadline`, `delay_alert_date`, `create_date`, `write_date`
- **`stock_move_stock_scrap_reason_tag_rel`**: `stock_move_id`, `stock_scrap_reason_tag_id`

---

## 3. Gold Star Schema (Inside `marts.duckdb`)

```mermaid
erDiagram
    FACT_SALES_ORDER_LINE }o--|| DIM_COMPANY : belongs_to
    FACT_SALES_ORDER_LINE }o--|| DIM_CUSTOMER : ordered_by
    FACT_SALES_ORDER_LINE }o--|| DIM_PRODUCT : sells
    FACT_SALES_ORDER_LINE }o--|| DIM_SALES_TEAM : channel
    FACT_SALES_ORDER_LINE }o--|| DIM_DATE : ordered_on

    FACT_MO }o--|| DIM_COMPANY : belongs_to
    FACT_MO }o--|| DIM_PRODUCT : produces
    FACT_MO }o--|| DIM_DATE : planned_or_finished

    FACT_MO_MOVE }o--|| FACT_MO : links_to
    FACT_MO_MOVE }o--|| DIM_PRODUCT : component_or_output
    FACT_MO_MOVE }o--|| DIM_COMPANY : belongs_to

    FACT_WORKORDER }o--|| FACT_MO : executes
    FACT_WORKORDER }o--|| DIM_WORKCENTER : runs_on

    DIM_COMPANY ||--o{ DIM_CURRENCY_RATE : rates
```

### Key Gold Mart Tables
- **`fact_sales_order_line`** (grain: `sale_order_line.id`): Order & line state, dates, channel, salesperson, customer, product/category (nullable for non-product/section/note lines), `line_kind`, quantities (`product_uom_qty`, `qty_delivered`, `qty_invoiced`), normalized base qty via `uom_uom`, discount, and `DECIMAL(18, 4)` amounts in both `txn` and `company` currency.
- **`fact_mrp_production`** (grain: `mrp_production.id`): State, finished product, BoM reference, optional linked `sale_line_id`, planned vs. produced qty, planned/actual dates, on-time flag, delay hours, `is_outdated_bom`, total actual component move value, total scrap qty/value (`stock_move.is_scrap = true`), work order real duration & cost.
- **`fact_mrp_component_move`** (grain: `stock_move.id` where `raw_material_production_id IS NOT NULL` or `is_scrap = true`): Component consumption & scrap moves with scrap reason tags and normalized UoM quantities.
- **`fact_mrp_workorder`** (grain: `mrp_workorder.id`): Planned vs. actual duration, delay variance, work center cost basis.
- **Daily Rollup Marts:** `mart_sales_daily`, `mart_mrp_daily`.

---

## 4. Financial Precision & Multi-Company Management Reporting

> Multi-company **management reporting** (not statutory accounting consolidation with intercompany eliminations).

1. Store all monetary measures as **`DECIMAL(18, 4)`** (display rounded to currency `decimal_places`).
2. Preserve `txn_currency_id`, `amount_txn`, `company_currency_id`, `amount_company`, and source `sale_order.currency_rate`.
3. Deterministic FX lookup via DuckDB **`ASOF JOIN`** against `res_currency_rate` (`company_id` match preferred over global `company_id IS NULL`, effective date `<= txn_date`).
4. Surface explicit **missing-rate warnings** when a rate is unavailable — never silently zero or drop rows.

---

## 5. Verified Recursive UoM Normalization (Odoo 20)

Uses the exact verified columns from `odoo_schema.sql` (`relative_uom_id`, `relative_factor numeric NOT NULL`):

```sql
WITH RECURSIVE uom_chain AS (
    SELECT
        id AS uom_id,
        id AS root_uom_id,
        CAST(1.0 AS DECIMAL(24, 12)) AS factor_to_root,
        relative_uom_id
    FROM raw_uom_uom
    WHERE relative_uom_id IS NULL OR relative_uom_id = id

    UNION ALL

    SELECT
        u.id AS uom_id,
        c.root_uom_id,
        c.factor_to_root * CAST(u.relative_factor AS DECIMAL(24, 12)) AS factor_to_root,
        u.relative_uom_id
    FROM raw_uom_uom u
    JOIN uom_chain c ON u.relative_uom_id = c.uom_id
    WHERE u.id != c.uom_id
)
SELECT * FROM uom_chain;
```

---

## 6. Manufacturing Metric Caution (Core vs. Advanced)

Evaluating *historical* manufacturing orders against *today's* BoM can mislead if BoMs were edited (note: `mrp_production.is_outdated_bom` flags outdated BoMs in Odoo 20!), components substituted, or rework occurred.
- **`0.3a` (Core):** MO counts/status, planned vs. produced qty, delays, completion trends, raw component & scrap moves (`stock_move.is_scrap`), work order durations.
- **`0.3b` (Advanced):** Historical BOM variance, unit manufacturing cost, valuation variance (`stock_move.value`), and `mrp_workcenter_productivity` OEE/downtime — enabled only after reconciliation tests pass against live Odoo 20 Community MOs.
