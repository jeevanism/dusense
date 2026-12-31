"""Reproducible DuckDB / Parquet benchmark runner."""

from __future__ import annotations

import platform
import time
from pathlib import Path
from typing import Any

import duckdb

from dusense.etl.marts import load_bronze_stats

BENCHMARK_QUERIES: list[tuple[str, str]] = [
    (
        "Executive Sales Summary (rollup)",
        """
        SELECT company_id, SUM(untaxed_amount_company), SUM(order_count)
        FROM mart_sales_daily
        WHERE order_state = 'sale'
        GROUP BY company_id
        """,
    ),
    (
        "Monthly Sales Trend (fact scan)",
        """
        SELECT strftime(order_date, '%Y-%m') AS ym, company_id,
               SUM(untaxed_amount_company) AS order_value,
               COUNT(DISTINCT order_id) AS orders
        FROM fact_sales_order_line
        WHERE order_state = 'sale' AND line_kind = 'product'
        GROUP BY 1, 2
        ORDER BY 1, 2
        """,
    ),
    (
        "Top 20 Customers (fact scan)",
        """
        SELECT partner_id, customer_name, SUM(untaxed_amount_company) AS val,
               COUNT(DISTINCT order_id) AS orders
        FROM fact_sales_order_line
        WHERE order_state = 'sale'
        GROUP BY 1, 2
        ORDER BY val DESC
        LIMIT 20
        """,
    ),
    (
        "DataGrid Slice (filter + sort + page)",
        """
        SELECT sale_line_id, order_name, order_date, customer_name, product_name,
               qty_ordered, untaxed_amount_company
        FROM fact_sales_order_line
        WHERE company_id = 1 AND order_state = 'sale' AND order_date >= DATE '2025-01-01'
        ORDER BY order_date DESC, sale_line_id DESC
        LIMIT 100 OFFSET 5000
        """,
    ),
    (
        "MRP Performance by Company",
        """
        SELECT company_id, state, COUNT(*) AS mos,
               SUM(qty_produced) AS produced,
               SUM(scrap_qty) AS scrapped,
               SUM(component_cost_company) AS mat_cost
        FROM fact_mrp_production
        GROUP BY 1, 2
        """,
    ),
]


def run_benchmark(bronze_dir: Path, marts_path: Path, threads: int = 4) -> dict[str, Any]:
    bronze_stats = load_bronze_stats(bronze_dir)
    marts_bytes = marts_path.stat().st_size

    con = duckdb.connect(str(marts_path), read_only=True)
    try:
        con.execute("SET enable_external_access = false")
        con.execute(f"SET threads = {threads}")
        con.execute("SET lock_configuration = true")

        sales_rows = int(
            con.execute("SELECT COUNT(*) FROM fact_sales_order_line").fetchone()[0]  # type: ignore[index]
        )
        mrp_rows = int(
            con.execute("SELECT COUNT(*) FROM fact_mrp_production").fetchone()[0]  # type: ignore[index]
        )

        results: list[dict[str, Any]] = []
        for name, query in BENCHMARK_QUERIES:
            t0 = time.perf_counter()
            con.execute(query).fetchall()
            cold_ms = (time.perf_counter() - t0) * 1000

            t1 = time.perf_counter()
            con.execute(query).fetchall()
            warm_ms = (time.perf_counter() - t1) * 1000

            results.append(
                {
                    "query": name,
                    "cold_ms": round(cold_ms, 2),
                    "warm_ms": round(warm_ms, 2),
                }
            )
    finally:
        con.close()

    return {
        "platform": platform.platform(),
        "processor": platform.processor() or "unknown",
        "threads": threads,
        "sales_line_rows": sales_rows,
        "mrp_order_rows": mrp_rows,
        "bronze_parquet_mb": round(bronze_stats["total_bytes"] / (1024 * 1024), 2),
        "marts_duckdb_mb": round(marts_bytes / (1024 * 1024), 2),
        "queries": results,
    }
