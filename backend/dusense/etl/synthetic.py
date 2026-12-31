"""Fast vectorized Odoo 20 Community synthetic Bronze Parquet generator (1M–10M+ rows)."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

import duckdb

logger = logging.getLogger(__name__)


def generate_synthetic_bronze(
    bronze_dir: Path,
    sales_lines: int = 1_000_000,
    mrp_orders: int | None = None,
    seed: int = 42,
) -> dict[str, int]:
    """Generate realistic Odoo 20 Community Bronze ZSTD Parquet files.

    Mirrors exact verified schema rules from odoo-20/odoo_schema.sql:
    - No stock_valuation_layer, uom_category, stock_scrap, ir_property, ir_translation
    - sale_order_line.product_uom_id (nullable product_id for text/note lines!)
    - stock_move.uom_id + is_scrap + value + scrap reason tags rel
    - uom_uom.relative_uom_id + relative_factor
    - product_category without complete_name (uses name jsonb + parent_path)
    - Multi-company (GBP, EUR, USD) + daily res_currency_rate
    """
    if mrp_orders is None:
        mrp_orders = max(500, sales_lines // 20)
    sales_orders = max(100, sales_lines // 4)
    customers = max(50, min(50_000, sales_orders // 5))
    products = 2_000

    if bronze_dir.exists():
        shutil.rmtree(bronze_dir)
    bronze_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(":memory:")
    con.execute(f"SELECT setseed({seed / 100.0:.4f})")
    counts: dict[str, int] = {}

    def _dump(table_name: str, sql_body: str, partition_col: str | None = None) -> None:
        out_dir = bronze_dir / table_name
        out_dir.mkdir(parents=True, exist_ok=True)
        con.execute(f"CREATE OR REPLACE TEMP TABLE _t AS {sql_body}")
        counts[table_name] = int(con.execute("SELECT COUNT(*) FROM _t").fetchone()[0])  # type: ignore[index]
        if partition_col:
            con.execute(
                f"""
                COPY (
                    SELECT *,
                           CAST(EXTRACT(YEAR FROM "{partition_col}") AS VARCHAR) AS _dusense_yr,
                           LPAD(CAST(EXTRACT(MONTH FROM "{partition_col}") AS VARCHAR), 2, '0') AS _dusense_mo
                    FROM _t
                ) TO '{out_dir.as_posix()}'
                (FORMAT PARQUET, COMPRESSION ZSTD, PARTITION_BY (_dusense_yr, _dusense_mo))
                """
            )
        else:
            con.execute(
                f"COPY _t TO '{(out_dir / 'part-0.parquet').as_posix()}' "
                "(FORMAT PARQUET, COMPRESSION ZSTD)"
            )

    try:
        _dump(
            "res_currency",
            """
            SELECT * FROM (VALUES
                (1, 'GBP', '£', 826, 2, 0.01::DECIMAL(10,4), 'before', true, TIMESTAMP '2026-01-01 00:00:00'),
                (2, 'EUR', '€', 978, 2, 0.01::DECIMAL(10,4), 'before', true, TIMESTAMP '2026-01-01 00:00:00'),
                (3, 'USD', '$', 840, 2, 0.01::DECIMAL(10,4), 'before', true, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, name, symbol, iso_numeric, decimal_places, rounding, position, active, write_date)
            """,
        )

        _dump(
            "res_currency_rate",
            """
            SELECT
                ROW_NUMBER() OVER (ORDER BY d, cid)::INTEGER AS id,
                cid AS currency_id,
                NULL::INTEGER AS company_id,
                CAST(d AS DATE) AS name,
                CAST(CASE cid
                    WHEN 1 THEN 1.0
                    WHEN 2 THEN 1.16 + 0.04 * sin(EXTRACT(DOY FROM d) / 30.0)
                    ELSE 1.27 + 0.05 * cos(EXTRACT(DOY FROM d) / 25.0)
                END AS DECIMAL(18, 6)) AS rate,
                CAST(d AS TIMESTAMP) AS write_date
            FROM generate_series(DATE '2024-01-01', DATE '2026-12-31', INTERVAL 1 DAY) t(d),
                 (VALUES (1), (2), (3)) c(cid)
            """,
        )

        _dump(
            "res_country",
            """
            SELECT * FROM (VALUES
                (1, 'GB', '{"en_US": "United Kingdom"}', 1, TIMESTAMP '2026-01-01 00:00:00'),
                (2, 'DE', '{"en_US": "Germany"}', 2, TIMESTAMP '2026-01-01 00:00:00'),
                (3, 'US', '{"en_US": "United States"}', 3, TIMESTAMP '2026-01-01 00:00:00'),
                (4, 'FR', '{"en_US": "France"}', 2, TIMESTAMP '2026-01-01 00:00:00'),
                (5, 'NL', '{"en_US": "Netherlands"}', 2, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, code, name, currency_id, write_date)
            """,
        )

        _dump(
            "res_company",
            """
            SELECT * FROM (VALUES
                (1, 'Apex Manufacturing UK Ltd', 1, 1, NULL::INTEGER, '1/', 'Europe/London', true, TIMESTAMP '2026-01-01 00:00:00'),
                (2, 'Apex GmbH', 2, 2, 1, '1/2/', 'Europe/Berlin', true, TIMESTAMP '2026-01-01 00:00:00'),
                (3, 'Apex North America Inc', 3, 3, 1, '1/3/', 'America/New_York', true, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, name, partner_id, currency_id, parent_id, parent_path, tz, active, write_date)
            """,
        )

        _dump(
            "res_partner",
            f"""
            SELECT
                i::INTEGER AS id,
                (1 + (i % 3))::INTEGER AS company_id,
                'Customer ' || i::VARCHAR AS name,
                'Customer ' || i::VARCHAR AS complete_name,
                i::INTEGER AS commercial_partner_id,
                NULL::INTEGER AS parent_id,
                (1 + (i % 20))::INTEGER AS user_id,
                (1 + (i % 5))::INTEGER AS country_id,
                NULL::INTEGER AS state_id,
                'City ' || (i % 40)::VARCHAR AS city,
                true AS is_company,
                (i % 15)::INTEGER AS customer_rank,
                0::INTEGER AS supplier_rank,
                true AS active,
                TIMESTAMP '2026-06-01 00:00:00' AS write_date
            FROM generate_series(1, {customers}) t(i)
            """,
        )

        _dump(
            "res_users",
            """
            SELECT
                i::INTEGER AS id,
                (1 + (i % 3))::INTEGER AS company_id,
                i::INTEGER AS partner_id,
                (1 + (i % 5))::INTEGER AS sale_team_id,
                true AS active,
                TIMESTAMP '2026-01-01 00:00:00' AS write_date
            FROM generate_series(1, 20) t(i)
            """,
        )

        _dump(
            "crm_team",
            """
            SELECT * FROM (VALUES
                (1, '{"en_US": "Direct B2B"}', 1, 1, true, TIMESTAMP '2026-01-01 00:00:00'),
                (2, '{"en_US": "eCommerce"}', 1, 2, true, TIMESTAMP '2026-01-01 00:00:00'),
                (3, '{"en_US": "Distributor Network"}', 2, 3, true, TIMESTAMP '2026-01-01 00:00:00'),
                (4, '{"en_US": "Marketplaces"}', 3, 4, true, TIMESTAMP '2026-01-01 00:00:00'),
                (5, '{"en_US": "OEM Contracts"}', 1, 5, true, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, name, company_id, user_id, active, write_date)
            """,
        )

        # Odoo 20 UoM hierarchy (NO uom_category; uses relative_uom_id + relative_factor)
        _dump(
            "uom_uom",
            """
            SELECT * FROM (VALUES
                (1, '{"en_US": "Units"}', NULL::INTEGER, 1.0::DECIMAL(18,6), 1.0::DECIMAL(18,6), '1/', true, TIMESTAMP '2026-01-01 00:00:00'),
                (2, '{"en_US": "Dozen"}', 1, 12.0::DECIMAL(18,6), 12.0::DECIMAL(18,6), '1/2/', true, TIMESTAMP '2026-01-01 00:00:00'),
                (3, '{"en_US": "kg"}', NULL::INTEGER, 1.0::DECIMAL(18,6), 1.0::DECIMAL(18,6), '3/', true, TIMESTAMP '2026-01-01 00:00:00'),
                (4, '{"en_US": "Pallet (48 Units)"}', 2, 4.0::DECIMAL(18,6), 48.0::DECIMAL(18,6), '1/2/4/', true, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, name, relative_uom_id, relative_factor, factor, parent_path, active, write_date)
            """,
        )

        # NO complete_name in Odoo 20 product_category!
        _dump(
            "product_category",
            """
            SELECT * FROM (VALUES
                (1, '{"en_US": "All"}', NULL::INTEGER, '1/', NULL::INTEGER, TIMESTAMP '2026-01-01 00:00:00'),
                (2, '{"en_US": "Industrial Components"}', 1, '1/2/', NULL::INTEGER, TIMESTAMP '2026-01-01 00:00:00'),
                (3, '{"en_US": "Assemblies"}', 1, '1/3/', NULL::INTEGER, TIMESTAMP '2026-01-01 00:00:00'),
                (4, '{"en_US": "Finished Machines"}', 1, '1/4/', NULL::INTEGER, TIMESTAMP '2026-01-01 00:00:00'),
                (5, '{"en_US": "Spare Parts"}', 2, '1/2/5/', NULL::INTEGER, TIMESTAMP '2026-01-01 00:00:00'),
                (6, '{"en_US": "Raw Materials"}', 1, '1/6/', NULL::INTEGER, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, name, parent_id, parent_path, company_id, write_date)
            """,
        )

        _dump(
            "product_template",
            f"""
            SELECT
                i::INTEGER AS id,
                '{{"en_US": "Product ' || i::VARCHAR || '"}}' AS name,
                (2 + (i % 5))::INTEGER AS categ_id,
                CASE WHEN (i % 5) = 4 THEN 3 ELSE 1 END::INTEGER AS uom_id,
                NULL::INTEGER AS company_id,
                'consu' AS type,
                'SKU-' || LPAD(i::VARCHAR, 5, '0') AS default_code,
                NULL::VARCHAR AS barcode,
                CAST(15.0 + (i % 450) * 1.75 AS DECIMAL(18, 4)) AS list_price,
                true AS is_storable,
                true AS sale_ok,
                true AS purchase_ok,
                'none' AS tracking,
                true AS active,
                TIMESTAMP '2026-01-01 00:00:00' AS write_date
            FROM generate_series(1, {products}) t(i)
            """,
        )

        _dump(
            "product_product",
            f"""
            SELECT
                i::INTEGER AS id,
                i::INTEGER AS product_tmpl_id,
                'SKU-' || LPAD(i::VARCHAR, 5, '0') AS default_code,
                NULL::VARCHAR AS barcode,
                '{{"1": ' || ROUND((15.0 + (i % 450) * 1.75) * 0.58, 2)::VARCHAR || '}}' AS standard_price,
                CAST(15.0 + (i % 450) * 1.75 AS DECIMAL(18, 4)) AS lst_price,
                CAST(0.5 + (i % 25) * 0.4 AS DECIMAL(12, 3)) AS weight,
                CAST(0.01 + (i % 10) * 0.05 AS DECIMAL(12, 3)) AS volume,
                true AS active,
                TIMESTAMP '2026-01-01 00:00:00' AS write_date
            FROM generate_series(1, {products}) t(i)
            """,
        )

        _dump(
            "mrp_workcenter",
            """
            SELECT * FROM (VALUES
                (1, 1, 'CNC Machining Line A', 'CNC-A', 'normal', 95.0, 85.0, 10.0, 10.0, 88.0, true, TIMESTAMP '2026-01-01 00:00:00'),
                (2, 1, 'Assembly Bay 1', 'ASM-1', 'normal', 98.0, 55.0, 5.0, 5.0, 92.0, true, TIMESTAMP '2026-01-01 00:00:00'),
                (3, 2, 'Stamping Press DE', 'STP-DE', 'normal', 90.0, 92.0, 15.0, 12.0, 85.0, true, TIMESTAMP '2026-01-01 00:00:00'),
                (4, 3, 'Packaging Cell US', 'PKG-US', 'normal', 99.0, 48.0, 3.0, 3.0, 94.0, true, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, company_id, name, code, working_state, time_efficiency, costs_hour, time_start, time_stop, oee_target, active, write_date)
            """,
        )

        _dump(
            "stock_scrap_reason_tag",
            """
            SELECT * FROM (VALUES
                (1, '{"en_US": "Machining Defect"}', 1, TIMESTAMP '2026-01-01 00:00:00'),
                (2, '{"en_US": "Material Damage"}', 2, TIMESTAMP '2026-01-01 00:00:00'),
                (3, '{"en_US": "Quality Reject"}', 3, TIMESTAMP '2026-01-01 00:00:00')
            ) AS v(id, name, sequence, write_date)
            """,
        )

        _dump(
            "sale_order",
            f"""
            SELECT
                i::INTEGER AS id,
                'S' || LPAD(i::VARCHAR, 7, '0') AS name,
                (1 + (i % 3))::INTEGER AS company_id,
                (1 + (i % {customers}))::INTEGER AS partner_id,
                (1 + (i % 3))::INTEGER AS currency_id,
                CAST(CASE (1 + (i % 3)) WHEN 1 THEN 1.0 WHEN 2 THEN 1.17 ELSE 1.28 END AS DECIMAL(18, 6)) AS currency_rate,
                NULL::INTEGER AS pricelist_id,
                (1 + (i % 20))::INTEGER AS user_id,
                (1 + (i % 5))::INTEGER AS team_id,
                CASE WHEN (i % 10) = 0 THEN 'cancel' WHEN (i % 7) = 0 THEN 'draft' ELSE 'sale' END AS state,
                CASE WHEN (i % 10) = 0 THEN 'no' WHEN (i % 5) = 0 THEN 'to invoice' ELSE 'invoiced' END AS invoice_status,
                TIMESTAMP '2024-01-01 08:00:00' + ((i % 1095) * INTERVAL 1 DAY) + ((i % 600) * INTERVAL 1 MINUTE) AS date_order,
                TIMESTAMP '2024-01-08 17:00:00' + ((i % 1095) * INTERVAL 1 DAY) AS commitment_date,
                CAST(DATE '2024-01-15' + ((i % 1095) * INTERVAL 1 DAY) AS DATE) AS validity_date,
                CAST(0 AS DECIMAL(18, 4)) AS amount_untaxed,
                CAST(0 AS DECIMAL(18, 4)) AS amount_tax,
                CAST(0 AS DECIMAL(18, 4)) AS amount_total,
                CAST(0 AS DECIMAL(18, 4)) AS amount_unpaid,
                NULL::VARCHAR AS origin,
                NULL::VARCHAR AS client_order_ref,
                false AS locked,
                TIMESTAMP '2024-01-01 08:00:00' + ((i % 1095) * INTERVAL 1 DAY) AS create_date,
                TIMESTAMP '2024-01-01 09:00:00' + ((i % 1095) * INTERVAL 1 DAY) AS write_date
            FROM generate_series(1, {sales_orders}) t(i)
            """,
            partition_col="date_order",
        )

        # Include ~2% non-product text/note lines (nullable product_id!) + product_uom_id
        _dump(
            "sale_order_line",
            f"""
            SELECT
                i::INTEGER AS id,
                (1 + ((i - 1) % {sales_orders}))::INTEGER AS order_id,
                (1 + ((1 + ((i - 1) % {sales_orders})) % 3))::INTEGER AS company_id,
                (1 + ((1 + ((i - 1) % {sales_orders})) % 3))::INTEGER AS currency_id,
                (1 + ((1 + ((i - 1) % {sales_orders})) % {customers}))::INTEGER AS order_partner_id,
                (1 + ((1 + ((i - 1) % {sales_orders})) % 20))::INTEGER AS salesman_id,
                CASE WHEN (i % 50) = 0 THEN NULL ELSE (1 + (i % {products}))::INTEGER END AS product_id,
                CASE WHEN (i % 20) = 0 THEN 2 ELSE 1 END::INTEGER AS product_uom_id,
                CASE WHEN (((i - 1) % {sales_orders}) % 10) = 0 THEN 'cancel'
                     WHEN (((i - 1) % {sales_orders}) % 7) = 0 THEN 'draft'
                     ELSE 'sale' END AS state,
                CASE WHEN (i % 50) = 0 THEN 'line_note' ELSE NULL::VARCHAR END AS display_type,
                CASE WHEN (((i - 1) % {sales_orders}) % 5) = 0 THEN 'to invoice' ELSE 'invoiced' END AS invoice_status,
                'stock_move' AS qty_delivered_method,
                CAST(1 + (i % 25) AS DECIMAL(18, 4)) AS product_uom_qty,
                CAST(CASE WHEN (((i - 1) % {sales_orders}) % 10) = 0 THEN 0 ELSE 1 + (i % 25) END AS DECIMAL(18, 4)) AS qty_delivered,
                CAST(CASE WHEN (((i - 1) % {sales_orders}) % 5) = 0 THEN 0 ELSE 1 + (i % 25) END AS DECIMAL(18, 4)) AS qty_invoiced,
                CAST(0 AS DECIMAL(18, 4)) AS qty_to_invoice,
                CAST(CASE WHEN (i % 50) = 0 THEN 0 ELSE 15.0 + (i % 450) * 1.75 END AS DECIMAL(18, 4)) AS price_unit,
                CAST((i % 4) * 5.0 AS DECIMAL(10, 4)) AS discount,
                CAST(CASE WHEN (i % 50) = 0 THEN 0
                     ELSE (1 + (i % 25)) * (15.0 + (i % 450) * 1.75) * (1.0 - (i % 4) * 0.05)
                     END AS DECIMAL(18, 4)) AS price_subtotal,
                CAST(CASE WHEN (i % 50) = 0 THEN 0
                     ELSE (1 + (i % 25)) * (15.0 + (i % 450) * 1.75) * (1.0 - (i % 4) * 0.05) * 0.20
                     END AS DECIMAL(18, 4)) AS price_tax,
                CAST(CASE WHEN (i % 50) = 0 THEN 0
                     ELSE (1 + (i % 25)) * (15.0 + (i % 450) * 1.75) * (1.0 - (i % 4) * 0.05) * 1.20
                     END AS DECIMAL(18, 4)) AS price_total,
                CAST(CASE WHEN (((i - 1) % {sales_orders}) % 5) = 0 OR (i % 50) = 0 THEN 0
                     ELSE (1 + (i % 25)) * (15.0 + (i % 450) * 1.75) * (1.0 - (i % 4) * 0.05)
                     END AS DECIMAL(18, 4)) AS untaxed_amount_invoiced,
                CAST(0 AS DECIMAL(18, 4)) AS untaxed_amount_to_invoice,
                false AS is_downpayment,
                false AS is_expense,
                false AS is_optional,
                NULL::DECIMAL(18, 4) AS section_qty,
                TIMESTAMP '2024-01-01 08:00:00' + ((((i - 1) % {sales_orders}) % 1095) * INTERVAL 1 DAY) AS create_date,
                TIMESTAMP '2024-01-01 09:00:00' + ((((i - 1) % {sales_orders}) % 1095) * INTERVAL 1 DAY) AS write_date,
                CAST(CASE WHEN (i % 50) = 0 THEN 0
                     ELSE (1 + (i % 25)) * (15.0 + (i % 450) * 1.75) * (0.42 - (i % 4) * 0.05)
                     END AS DECIMAL(18, 4)) AS margin,
                CAST((15.0 + (i % 450) * 1.75) * 0.58 AS DECIMAL(18, 4)) AS purchase_price
            FROM generate_series(1, {sales_lines}) t(i)
            """,
            partition_col="create_date",
        )

        _dump(
            "mrp_production",
            f"""
            SELECT
                i::INTEGER AS id,
                'WH/MO/' || LPAD(i::VARCHAR, 6, '0') AS name,
                (1 + (i % 3))::INTEGER AS company_id,
                (1 + (i % {products}))::INTEGER AS product_id,
                1::INTEGER AS uom_id,
                (1 + (i % 200))::INTEGER AS bom_id,
                CASE WHEN (i % 3) = 0 THEN (1 + (i % {sales_lines}))::INTEGER ELSE NULL::INTEGER END AS sale_line_id,
                (1 + (i % 20))::INTEGER AS user_id,
                8::INTEGER AS location_src_id,
                8::INTEGER AS location_dest_id,
                CASE WHEN (i % 12) = 0 THEN 'cancel'
                     WHEN (i % 9) = 0 THEN 'progress'
                     WHEN (i % 8) = 0 THEN 'confirmed'
                     ELSE 'done' END AS state,
                'assigned' AS reservation_state,
                '0' AS priority,
                NULL::VARCHAR AS origin,
                CAST(10 + (i % 100) AS DECIMAL(18, 4)) AS product_qty,
                CAST(CASE WHEN (i % 12) = 0 THEN 0
                     WHEN (i % 9) = 0 THEN (10 + (i % 100)) * 0.5
                     ELSE 10 + (i % 100) END AS DECIMAL(18, 4)) AS qty_producing,
                (i % 17) = 0 AS is_outdated_bom,
                TIMESTAMP '2024-01-05 18:00:00' + ((i % 1080) * INTERVAL 1 DAY) AS date_deadline,
                TIMESTAMP '2024-01-01 07:00:00' + ((i % 1080) * INTERVAL 1 DAY) AS date_start,
                CASE WHEN (i % 12) = 0 OR (i % 9) = 0 OR (i % 8) = 0 THEN NULL
                     ELSE TIMESTAMP '2024-01-01 07:00:00' + ((i % 1080) * INTERVAL 1 DAY)
                          + (((2 + (i % 6))) * INTERVAL 1 DAY) END AS date_finished,
                CAST(120 + (i % 240) AS DECIMAL(18, 4)) AS duration_expected,
                CAST(110 + (i % 280) AS DECIMAL(18, 4)) AS duration,
                CAST((i % 5) * 12.5 AS DECIMAL(18, 4)) AS extra_cost,
                TIMESTAMP '2024-01-01 06:00:00' + ((i % 1080) * INTERVAL 1 DAY) AS create_date,
                TIMESTAMP '2024-01-02 06:00:00' + ((i % 1080) * INTERVAL 1 DAY) AS write_date
            FROM generate_series(1, {mrp_orders}) t(i)
            """,
            partition_col="date_start",
        )

        _dump(
            "mrp_workorder",
            f"""
            SELECT
                i::INTEGER AS id,
                'Operation ' || (1 + (i % 3))::VARCHAR AS name,
                (1 + (i % 4))::INTEGER AS workcenter_id,
                (1 + ((i - 1) % {mrp_orders}))::INTEGER AS production_id,
                (1 + (i % 3))::INTEGER AS operation_id,
                CASE WHEN (((i - 1) % {mrp_orders}) % 12) = 0 THEN 'cancel'
                     WHEN (((i - 1) % {mrp_orders}) % 9) = 0 THEN 'progress'
                     ELSE 'done' END AS state,
                CAST(10 + (i % 80) AS DECIMAL(18, 4)) AS qty_produced,
                CAST(0 AS DECIMAL(18, 4)) AS qty_reported_from_previous_wo,
                CAST(45 + (i % 90) AS DECIMAL(18, 4)) AS duration_expected,
                CAST(40 + (i % 110) AS DECIMAL(18, 4)) AS duration,
                CAST(3.0 AS DECIMAL(18, 4)) AS duration_unit,
                CAST(55.0 + (i % 4) * 12.0 AS DECIMAL(18, 4)) AS costs_hour,
                CAST(((40 + (i % 110)) / 60.0) * (55.0 + (i % 4) * 12.0) AS DECIMAL(18, 4)) AS cost,
                TIMESTAMP '2024-01-01 07:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS date_start,
                TIMESTAMP '2024-01-01 09:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS date_finished,
                TIMESTAMP '2024-01-01 07:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS production_date,
                TIMESTAMP '2024-01-01 06:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS create_date,
                TIMESTAMP '2024-01-01 09:30:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS write_date
            FROM generate_series(1, {mrp_orders * 2}) t(i)
            """,
            partition_col="create_date",
        )

        # Component consumption + scrap moves directly on stock_move (NO stock_scrap / stock_valuation_layer!)
        _dump(
            "stock_move",
            f"""
            SELECT
                i::INTEGER AS id,
                (1 + (i % {products}))::INTEGER AS product_id,
                (1 + ((1 + ((i - 1) % {mrp_orders})) % 3))::INTEGER AS company_id,
                (1 + ((1 + ((i - 1) % {mrp_orders})) % 3))::INTEGER AS warehouse_id,
                CASE WHEN (i % 6) = 0 THEN 3 ELSE 1 END::INTEGER AS uom_id,
                8::INTEGER AS location_id,
                15::INTEGER AS location_dest_id,
                NULL::INTEGER AS picking_id,
                NULL::INTEGER AS production_id,
                (1 + ((i - 1) % {mrp_orders}))::INTEGER AS raw_material_production_id,
                NULL::INTEGER AS workorder_id,
                NULL::INTEGER AS bom_line_id,
                NULL::INTEGER AS byproduct_id,
                NULL::INTEGER AS sale_line_id,
                NULL::INTEGER AS unbuild_id,
                NULL::INTEGER AS consume_unbuild_id,
                NULL::INTEGER AS origin_returned_move_id,
                'done' AS state,
                'WH/MO/' || LPAD((1 + ((i - 1) % {mrp_orders}))::VARCHAR, 6, '0') AS origin,
                'MOV/' || LPAD(i::VARCHAR, 7, '0') AS reference,
                CAST(2 + (i % 20) AS DECIMAL(18, 4)) AS product_qty,
                CAST(2 + (i % 20) AS DECIMAL(18, 4)) AS product_uom_qty,
                CAST(2 + (i % 20) AS DECIMAL(18, 4)) AS quantity,
                CAST(2 + (i % 20) AS DECIMAL(18, 4)) AS quantity_product_uom,
                true AS picked,
                (i % 25) = 0 AS is_scrap,
                false AS is_inventory,
                false AS additional,
                false AS should_replenish_scrapped,
                false AS is_in,
                true AS is_out,
                false AS is_dropship,
                false AS to_refund,
                CAST(8.5 + (i % 60) * 1.1 AS DECIMAL(18, 4)) AS price_unit,
                CAST(0 AS DECIMAL(10, 4)) AS cost_share,
                CAST((2 + (i % 20)) * (8.5 + (i % 60) * 1.1) AS DECIMAL(18, 4)) AS value,
                TIMESTAMP '2024-01-01 08:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS date,
                TIMESTAMP '2024-01-05 18:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS date_deadline,
                NULL::TIMESTAMP AS delay_alert_date,
                TIMESTAMP '2024-01-01 07:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS create_date,
                TIMESTAMP '2024-01-01 10:00:00' + ((((i - 1) % {mrp_orders}) % 1080) * INTERVAL 1 DAY) AS write_date
            FROM generate_series(1, {mrp_orders * 3}) t(i)
            """,
            partition_col="date",
        )

        _dump(
            "stock_move_stock_scrap_reason_tag_rel",
            f"""
            SELECT
                i::INTEGER AS stock_move_id,
                (1 + ((i // 25) % 3))::INTEGER AS stock_scrap_reason_tag_id
            FROM generate_series(25, {mrp_orders * 3}, 25) t(i)
            """,
        )
    finally:
        con.close()

    logger.info("Generated synthetic Odoo 20 Community Bronze dataset: %s", counts)
    return counts
