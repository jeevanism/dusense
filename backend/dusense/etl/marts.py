"""Medallion builder: Bronze ZSTD Parquet -> Silver SQL views -> self-contained marts.duckdb."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import duckdb

logger = logging.getLogger(__name__)

# Core Bronze tables expected for Gold Sales + Manufacturing star schema
REQUIRED_BRONZE_TABLES = [
    "res_company",
    "res_currency",
    "res_currency_rate",
    "res_country",
    "res_partner",
    "res_users",
    "crm_team",
    "uom_uom",
    "product_category",
    "product_template",
    "product_product",
    "mrp_workcenter",
    "sale_order",
    "sale_order_line",
    "mrp_production",
    "mrp_workorder",
    "stock_move",
]

OPTIONAL_BRONZE_TABLES = [
    "stock_scrap_reason_tag",
    "stock_move_stock_scrap_reason_tag_rel",
]


def _json_label_expr(col: str, preferred_lang: str) -> str:
    """Flatten Odoo 20 jsonb translated text stored as JSON string or struct."""
    return (
        f"COALESCE("
        f"CASE WHEN typeof({col}) = 'VARCHAR' THEN "
        f"  COALESCE(json_extract_string({col}, '$.{preferred_lang}'), "
        f"           json_extract_string({col}, '$.en_US'), "
        f"           {col}) "
        f"ELSE CAST({col} AS VARCHAR) END, '')"
    )


def _parquet_glob(bronze_dir: Path, table_name: str) -> str:
    return (bronze_dir / table_name / "**" / "*.parquet").as_posix()


def build_marts_duckdb(
    bronze_dir: Path,
    output_duckdb_path: Path,
    preferred_lang: str = "en_US",
    temp_dir: Path | None = None,
) -> dict[str, int]:
    """Build a self-contained Gold marts.duckdb from Bronze ZSTD Parquet files.

    After materializing Gold tables, all external Parquet views are dropped so
    the resulting marts.duckdb runs cleanly with read_only=True AND
    enable_external_access=false.
    """
    output_duckdb_path.parent.mkdir(parents=True, exist_ok=True)
    if output_duckdb_path.exists():
        output_duckdb_path.unlink()

    con = duckdb.connect(str(output_duckdb_path))
    row_counts: dict[str, int] = {}
    try:
        if temp_dir:
            temp_dir.mkdir(parents=True, exist_ok=True)
            con.execute(f"SET temp_directory = '{temp_dir.as_posix()}'")

        # 1. Register Bronze Parquet files as temporary Silver source views
        for tbl in REQUIRED_BRONZE_TABLES:
            files = list((bronze_dir / tbl).rglob("*.parquet"))
            if not files:
                raise FileNotFoundError(f"Missing required Bronze Parquet table: {tbl}")
            con.execute(
                f"CREATE TEMP VIEW raw_{tbl} AS "
                f"SELECT * FROM read_parquet('{_parquet_glob(bronze_dir, tbl)}', "
                f"hive_partitioning=true, union_by_name=true)"
            )

        has_scrap_tags = all(
            list((bronze_dir / t).rglob("*.parquet")) for t in OPTIONAL_BRONZE_TABLES
        )
        if has_scrap_tags:
            for tbl in OPTIONAL_BRONZE_TABLES:
                con.execute(
                    f"CREATE TEMP VIEW raw_{tbl} AS "
                    f"SELECT * FROM read_parquet('{_parquet_glob(bronze_dir, tbl)}', "
                    f"hive_partitioning=true, union_by_name=true)"
                )

        sol_cols = {r[0] for r in con.execute("DESCRIBE raw_sale_order_line").fetchall()}
        has_sale_margin = {"margin", "purchase_price"}.issubset(sol_cols)
        mo_cols = {r[0] for r in con.execute("DESCRIBE raw_mrp_production").fetchall()}
        has_mo_sale_link = "sale_line_id" in mo_cols

        # 2. Silver: recursive Odoo 20 UoM chain (relative_uom_id + relative_factor)
        con.execute(
            """
            CREATE TABLE dim_uom AS
            WITH RECURSIVE uom_chain AS (
                SELECT
                    id AS uom_id,
                    id AS root_uom_id,
                    CAST(1.0 AS DECIMAL(24, 12)) AS factor_to_root,
                    relative_uom_id,
                    name
                FROM raw_uom_uom
                WHERE relative_uom_id IS NULL OR relative_uom_id = id

                UNION ALL

                SELECT
                    u.id AS uom_id,
                    c.root_uom_id,
                    CAST(c.factor_to_root * COALESCE(CAST(u.relative_factor AS DECIMAL(24, 12)), 1.0)
                         AS DECIMAL(24, 12)) AS factor_to_root,
                    u.relative_uom_id,
                    u.name
                FROM raw_uom_uom u
                INNER JOIN uom_chain c ON u.relative_uom_id = c.uom_id
                WHERE u.id != c.uom_id
            )
            SELECT
                uom_id,
                root_uom_id,
                factor_to_root,
                """
            + _json_label_expr("name", preferred_lang)
            + """ AS uom_name
            FROM uom_chain
            """
        )

        # 3. Silver -> Gold Dimensions
        con.execute(
            """
            CREATE TABLE dim_currency AS
            SELECT
                id AS currency_id,
                name AS code,
                symbol,
                COALESCE(decimal_places, 2) AS decimal_places,
                COALESCE(active, true) AS active
            FROM raw_res_currency
            """
        )

        con.execute(
            """
            CREATE TABLE dim_currency_rate AS
            SELECT
                id AS rate_id,
                currency_id,
                company_id,
                CAST(name AS DATE) AS rate_date,
                CAST(COALESCE(rate, 1.0) AS DECIMAL(24, 12)) AS rate
            FROM raw_res_currency_rate
            ORDER BY currency_id, company_id NULLS FIRST, rate_date
            """
        )

        con.execute(
            """
            CREATE TABLE dim_company AS
            SELECT
                c.id AS company_id,
                c.name AS company_name,
                c.currency_id AS company_currency_id,
                cur.code AS company_currency_code,
                cur.symbol AS company_currency_symbol,
                c.parent_id,
                COALESCE(c.tz, 'UTC') AS timezone,
                COALESCE(c.active, true) AS active
            FROM raw_res_company c
            LEFT JOIN dim_currency cur ON c.currency_id = cur.currency_id
            """
        )

        con.execute(
            f"""
            CREATE TABLE dim_customer AS
            SELECT
                p.id AS partner_id,
                COALESCE(p.commercial_partner_id, p.id) AS commercial_partner_id,
                p.name AS customer_name,
                COALESCE(p.complete_name, p.name) AS complete_name,
                p.company_id,
                p.city,
                c.code AS country_code,
                {_json_label_expr("c.name", preferred_lang)} AS country_name,
                COALESCE(p.is_company, false) AS is_company,
                COALESCE(p.customer_rank, 0) AS customer_rank,
                COALESCE(p.active, true) AS active
            FROM raw_res_partner p
            LEFT JOIN raw_res_country c ON p.country_id = c.id
            """
        )

        con.execute(
            f"""
            CREATE TABLE dim_sales_team AS
            SELECT
                t.id AS team_id,
                {_json_label_expr("t.name", preferred_lang)} AS team_name,
                t.company_id,
                COALESCE(t.active, true) AS active
            FROM raw_crm_team t
            """
        )

        con.execute(
            """
            CREATE TABLE dim_salesperson AS
            SELECT
                u.id AS user_id,
                p.name AS salesperson_name,
                u.company_id,
                COALESCE(u.active, true) AS active
            FROM raw_res_users u
            LEFT JOIN raw_res_partner p ON u.partner_id = p.id
            """
        )

        # Reconstruct product category path from parent_path + jsonb name (no complete_name in v20!)
        cat_rows = con.execute(
            f"""
            SELECT id, {_json_label_expr("name", preferred_lang)} AS label, parent_path
            FROM raw_product_category
            """
        ).fetchall()
        cat_labels = {int(r[0]): str(r[1]) for r in cat_rows}
        cat_paths: list[tuple[int, str, str]] = []
        for cid, label, ppath in cat_rows:
            if ppath:
                parts = [int(x) for x in str(ppath).strip("/").split("/") if x.isdigit()]
                full_path = " / ".join(cat_labels.get(pid, str(pid)) for pid in parts)
            else:
                full_path = str(label)
            cat_paths.append((int(cid), str(label), full_path))

        con.execute(
            """
            CREATE TABLE dim_product_category (
                categ_id INTEGER,
                category_name VARCHAR,
                category_path VARCHAR
            )
            """
        )
        if cat_paths:
            con.executemany(
                "INSERT INTO dim_product_category VALUES (?, ?, ?)",
                cat_paths,
            )

        con.execute(
            f"""
            CREATE TABLE dim_product AS
            SELECT
                pp.id AS product_id,
                pp.product_tmpl_id,
                COALESCE(pp.default_code, pt.default_code, '') AS sku,
                {_json_label_expr("pt.name", preferred_lang)} AS product_name,
                pt.categ_id,
                COALESCE(pc.category_name, 'Uncategorized') AS category_name,
                COALESCE(pc.category_path, 'Uncategorized') AS category_path,
                pt.type AS product_type,
                pt.uom_id,
                u.uom_name,
                CAST(COALESCE(pp.lst_price, pt.list_price, 0) AS DECIMAL(18, 4)) AS list_price,
                COALESCE(pp.active, true) AS active
            FROM raw_product_product pp
            INNER JOIN raw_product_template pt ON pp.product_tmpl_id = pt.id
            LEFT JOIN dim_product_category pc ON pt.categ_id = pc.categ_id
            LEFT JOIN dim_uom u ON pt.uom_id = u.uom_id
            """
        )

        con.execute(
            """
            CREATE TABLE dim_workcenter AS
            SELECT
                id AS workcenter_id,
                company_id,
                name AS workcenter_name,
                code AS workcenter_code,
                CAST(COALESCE(time_efficiency, 100.0) AS DECIMAL(10, 4)) AS time_efficiency,
                CAST(COALESCE(costs_hour, 0.0) AS DECIMAL(18, 4)) AS costs_hour,
                CAST(COALESCE(oee_target, 0.0) AS DECIMAL(10, 4)) AS oee_target,
                COALESCE(active, true) AS active
            FROM raw_mrp_workcenter
            """
        )

        # 4. Gold Fact: Sales Order Lines
        margin_select = (
            """
            CAST(COALESCE(sol.margin, 0) AS DECIMAL(18, 4)) AS margin_txn,
            CAST(COALESCE(sol.purchase_price, 0) AS DECIMAL(18, 4)) AS purchase_price_txn,
            """
            if has_sale_margin
            else """
            CAST(NULL AS DECIMAL(18, 4)) AS margin_txn,
            CAST(NULL AS DECIMAL(18, 4)) AS purchase_price_txn,
            """
        )

        # Use sale_order.currency_rate when available (>0) to convert txn -> company currency
        con.execute(
            f"""
            CREATE TABLE fact_sales_order_line AS
            SELECT
                sol.id AS sale_line_id,
                sol.order_id,
                so.name AS order_name,
                so.company_id,
                comp.company_name,
                COALESCE(so.currency_id, sol.currency_id, comp.company_currency_id) AS txn_currency_id,
                comp.company_currency_id,
                CAST(COALESCE(NULLIF(so.currency_rate, 0), 1.0) AS DECIMAL(24, 12)) AS order_currency_rate,
                so.partner_id,
                COALESCE(cust.customer_name, 'Unknown') AS customer_name,
                COALESCE(cust.country_code, '') AS country_code,
                so.team_id,
                COALESCE(tm.team_name, 'Unassigned') AS team_name,
                so.user_id AS salesman_id,
                COALESCE(sp.salesperson_name, 'Unassigned') AS salesperson_name,
                sol.product_id,
                COALESCE(prod.product_name, 'Non-Product / Note') AS product_name,
                COALESCE(prod.sku, '') AS sku,
                prod.categ_id,
                COALESCE(prod.category_name, 'Non-Product') AS category_name,
                COALESCE(prod.category_path, 'Non-Product') AS category_path,
                sol.product_uom_id AS uom_id,
                so.state AS order_state,
                so.invoice_status,
                CASE
                    WHEN sol.display_type IS NOT NULL THEN sol.display_type
                    WHEN sol.product_id IS NULL THEN 'text'
                    WHEN COALESCE(sol.is_downpayment, false) THEN 'downpayment'
                    WHEN COALESCE(sol.is_expense, false) THEN 'expense'
                    ELSE 'product'
                END AS line_kind,
                CAST(so.date_order AS DATE) AS order_date,
                so.date_order AS order_ts_utc,
                CAST(COALESCE(sol.product_uom_qty, 0) AS DECIMAL(18, 4)) AS qty_ordered,
                CAST(COALESCE(sol.product_uom_qty, 0) * COALESCE(u.factor_to_root, 1.0)
                     AS DECIMAL(18, 4)) AS qty_ordered_base,
                CAST(COALESCE(sol.qty_delivered, 0) AS DECIMAL(18, 4)) AS qty_delivered,
                CAST(COALESCE(sol.qty_invoiced, 0) AS DECIMAL(18, 4)) AS qty_invoiced,
                CAST(COALESCE(sol.price_unit, 0) AS DECIMAL(18, 4)) AS price_unit_txn,
                CAST(COALESCE(sol.discount, 0) AS DECIMAL(10, 4)) AS discount_pct,
                CAST(COALESCE(sol.price_subtotal, 0) AS DECIMAL(18, 4)) AS untaxed_amount_txn,
                CAST(COALESCE(sol.price_total, 0) AS DECIMAL(18, 4)) AS total_amount_txn,
                CAST(COALESCE(sol.price_subtotal, 0) / COALESCE(NULLIF(so.currency_rate, 0), 1.0)
                     AS DECIMAL(18, 4)) AS untaxed_amount_company,
                CAST(COALESCE(sol.price_total, 0) / COALESCE(NULLIF(so.currency_rate, 0), 1.0)
                     AS DECIMAL(18, 4)) AS total_amount_company,
                {margin_select}
                CAST(COALESCE(sol.untaxed_amount_invoiced, 0) / COALESCE(NULLIF(so.currency_rate, 0), 1.0)
                     AS DECIMAL(18, 4)) AS invoiced_amount_company
            FROM raw_sale_order_line sol
            INNER JOIN raw_sale_order so ON sol.order_id = so.id
            LEFT JOIN dim_company comp ON so.company_id = comp.company_id
            LEFT JOIN dim_customer cust ON so.partner_id = cust.partner_id
            LEFT JOIN dim_sales_team tm ON so.team_id = tm.team_id
            LEFT JOIN dim_salesperson sp ON so.user_id = sp.user_id
            LEFT JOIN dim_product prod ON sol.product_id = prod.product_id
            LEFT JOIN dim_uom u ON sol.product_uom_id = u.uom_id
            ORDER BY so.company_id, CAST(so.date_order AS DATE), sol.id
            """
        )

        # 5. Gold Fact: Manufacturing Component & Scrap Moves (stock_move.is_scrap + value!)
        scrap_tag_join = (
            f"""
            LEFT JOIN (
                SELECT
                    rel.stock_move_id,
                    string_agg({_json_label_expr("tag.name", preferred_lang)}, ', ') AS scrap_reasons
                FROM raw_stock_move_stock_scrap_reason_tag_rel rel
                INNER JOIN raw_stock_scrap_reason_tag tag ON rel.stock_scrap_reason_tag_id = tag.id
                GROUP BY rel.stock_move_id
            ) st ON sm.id = st.stock_move_id
            """
            if has_scrap_tags
            else "LEFT JOIN (SELECT NULL::INTEGER AS stock_move_id, NULL::VARCHAR AS scrap_reasons) st ON 1=0"
        )

        con.execute(
            f"""
            CREATE TABLE fact_mrp_component_move AS
            SELECT
                sm.id AS move_id,
                COALESCE(sm.raw_material_production_id, sm.production_id) AS production_id,
                sm.company_id,
                sm.product_id,
                prod.product_name,
                prod.category_name,
                sm.uom_id,
                sm.state,
                CASE
                    WHEN COALESCE(sm.is_scrap, false) THEN 'scrap'
                    WHEN sm.raw_material_production_id IS NOT NULL THEN 'component_consumption'
                    ELSE 'finished_output'
                END AS move_kind,
                COALESCE(sm.is_scrap, false) AS is_scrap,
                st.scrap_reasons,
                CAST(sm.date AS DATE) AS move_date,
                CAST(COALESCE(sm.product_uom_qty, 0) AS DECIMAL(18, 4)) AS qty_planned,
                CAST(COALESCE(sm.quantity, 0) AS DECIMAL(18, 4)) AS qty_done,
                CAST(COALESCE(sm.quantity, 0) * COALESCE(u.factor_to_root, 1.0)
                     AS DECIMAL(18, 4)) AS qty_done_base,
                CAST(COALESCE(sm.value, 0) AS DECIMAL(18, 4)) AS move_value_company
            FROM raw_stock_move sm
            LEFT JOIN dim_product prod ON sm.product_id = prod.product_id
            LEFT JOIN dim_uom u ON sm.uom_id = u.uom_id
            {scrap_tag_join}
            WHERE sm.raw_material_production_id IS NOT NULL
               OR sm.production_id IS NOT NULL
               OR COALESCE(sm.is_scrap, false) = true
            ORDER BY sm.company_id, CAST(sm.date AS DATE), sm.id
            """
        )

        # 6. Gold Fact: Work Orders
        con.execute(
            """
            CREATE TABLE fact_mrp_workorder AS
            SELECT
                wo.id AS workorder_id,
                wo.production_id,
                wo.workcenter_id,
                wc.workcenter_name,
                wc.company_id,
                wo.name AS operation_name,
                wo.state,
                CAST(wo.date_start AS DATE) AS workorder_date,
                wo.date_start,
                wo.date_finished,
                CAST(COALESCE(wo.qty_produced, 0) AS DECIMAL(18, 4)) AS qty_produced,
                CAST(COALESCE(wo.duration_expected, 0) AS DECIMAL(18, 4)) AS duration_expected_min,
                CAST(COALESCE(wo.duration, 0) AS DECIMAL(18, 4)) AS duration_real_min,
                CAST(COALESCE(wo.cost, 0) AS DECIMAL(18, 4)) AS workorder_cost_company
            FROM raw_mrp_workorder wo
            LEFT JOIN dim_workcenter wc ON wo.workcenter_id = wc.workcenter_id
            ORDER BY wo.production_id, wo.id
            """
        )

        # 7. Gold Fact: Manufacturing Orders
        sale_link_col = "mp.sale_line_id" if has_mo_sale_link else "NULL::INTEGER"
        con.execute(
            f"""
            CREATE TABLE fact_mrp_production AS
            WITH move_agg AS (
                SELECT
                    production_id,
                    SUM(CASE WHEN move_kind = 'component_consumption' AND state = 'done'
                             THEN move_value_company ELSE 0 END) AS component_cost_company,
                    SUM(CASE WHEN is_scrap AND state = 'done'
                             THEN qty_done ELSE 0 END) AS scrap_qty,
                    SUM(CASE WHEN is_scrap AND state = 'done'
                             THEN move_value_company ELSE 0 END) AS scrap_value_company
                FROM fact_mrp_component_move
                WHERE production_id IS NOT NULL
                GROUP BY production_id
            ),
            wo_agg AS (
                SELECT
                    production_id,
                    SUM(duration_expected_min) AS wo_duration_expected_min,
                    SUM(duration_real_min) AS wo_duration_real_min,
                    SUM(workorder_cost_company) AS wo_cost_company
                FROM fact_mrp_workorder
                GROUP BY production_id
            )
            SELECT
                mp.id AS production_id,
                mp.name AS mo_name,
                mp.company_id,
                comp.company_name,
                comp.company_currency_id,
                mp.product_id,
                prod.product_name,
                prod.category_name,
                mp.uom_id,
                mp.bom_id,
                {sale_link_col} AS sale_line_id,
                mp.state,
                COALESCE(mp.is_outdated_bom, false) AS is_outdated_bom,
                CAST(mp.date_start AS DATE) AS start_date,
                CAST(mp.date_finished AS DATE) AS finish_date,
                CAST(mp.date_deadline AS DATE) AS deadline_date,
                mp.date_start,
                mp.date_finished,
                mp.date_deadline,
                CAST(COALESCE(mp.product_qty, 0) AS DECIMAL(18, 4)) AS qty_planned,
                CAST(COALESCE(mp.qty_producing, 0) AS DECIMAL(18, 4)) AS qty_produced,
                CAST(COALESCE(mp.duration_expected, 0) AS DECIMAL(18, 4)) AS duration_expected_min,
                CAST(COALESCE(mp.duration, 0) AS DECIMAL(18, 4)) AS duration_real_min,
                CAST(COALESCE(mp.extra_cost, 0) AS DECIMAL(18, 4)) AS extra_cost_company,
                CAST(COALESCE(ma.component_cost_company, 0) AS DECIMAL(18, 4)) AS component_cost_company,
                CAST(COALESCE(ma.scrap_qty, 0) AS DECIMAL(18, 4)) AS scrap_qty,
                CAST(COALESCE(ma.scrap_value_company, 0) AS DECIMAL(18, 4)) AS scrap_value_company,
                CAST(COALESCE(wa.wo_cost_company, 0) AS DECIMAL(18, 4)) AS wo_cost_company,
                CASE
                    WHEN mp.state = 'done' AND mp.date_deadline IS NOT NULL AND mp.date_finished IS NOT NULL
                    THEN mp.date_finished <= mp.date_deadline
                    ELSE NULL
                END AS is_on_time
            FROM raw_mrp_production mp
            LEFT JOIN dim_company comp ON mp.company_id = comp.company_id
            LEFT JOIN dim_product prod ON mp.product_id = prod.product_id
            LEFT JOIN move_agg ma ON mp.id = ma.production_id
            LEFT JOIN wo_agg wa ON mp.id = wa.production_id
            ORDER BY mp.company_id, CAST(mp.date_start AS DATE), mp.id
            """
        )

        # 8. Gold Daily Rollup Marts (fast executive overview at 20M+ rows)
        con.execute(
            """
            CREATE TABLE mart_sales_daily AS
            SELECT
                order_date,
                company_id,
                company_currency_id,
                team_id,
                team_name,
                categ_id,
                category_name,
                order_state,
                COUNT(DISTINCT order_id) AS order_count,
                COUNT(*) AS line_count,
                SUM(qty_ordered) AS qty_ordered,
                SUM(qty_delivered) AS qty_delivered,
                SUM(untaxed_amount_company) AS untaxed_amount_company,
                SUM(total_amount_company) AS total_amount_company,
                SUM(invoiced_amount_company) AS invoiced_amount_company
            FROM fact_sales_order_line
            GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
            """
        )

        con.execute(
            """
            CREATE TABLE mart_mrp_daily AS
            SELECT
                start_date,
                company_id,
                company_currency_id,
                category_name,
                state,
                COUNT(*) AS mo_count,
                SUM(qty_planned) AS qty_planned,
                SUM(qty_produced) AS qty_produced,
                SUM(component_cost_company) AS component_cost_company,
                SUM(scrap_qty) AS scrap_qty,
                SUM(scrap_value_company) AS scrap_value_company,
                SUM(wo_cost_company) AS wo_cost_company,
                SUM(CASE WHEN is_on_time = true THEN 1 ELSE 0 END) AS on_time_count,
                SUM(CASE WHEN is_on_time IS NOT NULL THEN 1 ELSE 0 END) AS deadline_tracked_count
            FROM fact_mrp_production
            GROUP BY 1, 2, 3, 4, 5
            """
        )

        # 9. Date dimension spanning actual min..max dates
        con.execute(
            """
            CREATE TABLE dim_date AS
            WITH bounds AS (
                SELECT
                    LEAST(
                        COALESCE((SELECT MIN(order_date) FROM fact_sales_order_line), DATE '2024-01-01'),
                        COALESCE((SELECT MIN(start_date) FROM fact_mrp_production), DATE '2024-01-01')
                    ) AS min_d,
                    GREATEST(
                        COALESCE((SELECT MAX(order_date) FROM fact_sales_order_line), DATE '2026-12-31'),
                        COALESCE((SELECT MAX(start_date) FROM fact_mrp_production), DATE '2026-12-31')
                    ) AS max_d
            )
            SELECT
                CAST(d AS DATE) AS date_day,
                EXTRACT(YEAR FROM d)::INTEGER AS year,
                EXTRACT(QUARTER FROM d)::INTEGER AS quarter,
                EXTRACT(MONTH FROM d)::INTEGER AS month,
                strftime(d, '%Y-%m') AS year_month,
                weekofyear(d)::INTEGER AS iso_week,
                strftime(d, '%a') AS weekday_short
            FROM bounds, generate_series(min_d, max_d, INTERVAL 1 DAY) AS t(d)
            """
        )

        # Collect row counts for manifest & validation
        gold_tables = [
            "dim_company",
            "dim_currency",
            "dim_currency_rate",
            "dim_customer",
            "dim_sales_team",
            "dim_salesperson",
            "dim_product_category",
            "dim_product",
            "dim_uom",
            "dim_workcenter",
            "dim_date",
            "fact_sales_order_line",
            "fact_mrp_production",
            "fact_mrp_component_move",
            "fact_mrp_workorder",
            "mart_sales_daily",
            "mart_mrp_daily",
        ]
        for t in gold_tables:
            row_counts[t] = int(con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])  # type: ignore[index]

        # Build metadata table inside marts.duckdb so snapshot is self-describing
        con.execute("CREATE TABLE _dusense_meta (key VARCHAR PRIMARY KEY, value VARCHAR)")
        con.execute(
            "INSERT INTO _dusense_meta VALUES (?, ?), (?, ?)",
            [
                "odoo_version",
                "20.0-community",
                "row_counts_json",
                json.dumps(row_counts),
            ],
        )

        # Drop temp views (already session-scoped) & flush cleanly
        con.execute("CHECKPOINT")
    finally:
        con.close()

    logger.info("Built marts.duckdb at %s with counts=%s", output_duckdb_path, row_counts)
    return row_counts


def load_bronze_stats(bronze_dir: Path) -> dict[str, Any]:
    total_bytes = 0
    table_bytes: dict[str, int] = {}
    for p in bronze_dir.rglob("*.parquet"):
        size = p.stat().st_size
        total_bytes += size
        tbl = p.relative_to(bronze_dir).parts[0]
        table_bytes[tbl] = table_bytes.get(tbl, 0) + size
    return {"total_bytes": total_bytes, "table_bytes": table_bytes}
