"""Sales Analytics MVP endpoints (Executive Overview, Filters, Customer & Product Stories)."""

from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from dusense.api.v1.serializers import json_safe, rows_to_dicts
from dusense.core.deps import get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine, QueryPoolBusyError
from dusense.semantic.compiler import build_sales_fx_cte, compile_semantic_query
from dusense.semantic.validator import (
    SemanticPermissionError,
    SemanticQuerySpec,
    SemanticValidationError,
)

router = APIRouter(prefix="/api/v1/sales", tags=["sales"])


class SemanticQueryRequest(BaseModel):
    metrics: list[str]
    dimensions: list[str] = []
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    team_id: int | None = None
    order_state: str | None = None
    reporting_currency: str | None = None
    limit: int = 500


@router.post("/query")
def run_semantic_query(
    payload: SemanticQueryRequest,
    principal: Annotated[Principal, Depends(require_permission("sales:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
) -> dict[str, object]:
    spec = SemanticQuerySpec(
        model="sales_order_lines",
        metrics=payload.metrics,
        dimensions=payload.dimensions,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        team_id=payload.team_id,
        order_state=payload.order_state,
        reporting_currency=payload.reporting_currency,
        limit=payload.limit,
    )
    try:
        compiled = compile_semantic_query(spec, principal)
    except SemanticPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SemanticValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    t0 = time.perf_counter()
    try:
        snap_id, cols, rows = engine.execute(compiled.sql, compiled.params)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "snapshot_id": snap_id,
        "execution_ms": elapsed_ms,
        "reporting_currency": compiled.reporting_currency,
        "columns": cols,
        "rows": rows_to_dicts(cols, rows),
    }


@router.get("/filters")
def get_sales_filters(
    principal: Annotated[Principal, Depends(require_permission("sales:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
) -> dict[str, object]:
    """Return RLS-scoped dropdown options for companies, teams, currencies, and date bounds."""
    try:
        snap_id = engine.resolve_active_snapshot_id()
        if not snap_id:
            raise HTTPException(status_code=404, detail="No active snapshot published yet.")

        if principal.allowed_company_ids is None:
            _, c_cols, c_rows = engine.execute(
                "SELECT company_id, company_name, company_currency_code FROM dim_company ORDER BY company_id",
                snapshot_id=snap_id,
            )
        elif len(principal.allowed_company_ids) == 0:
            c_cols, c_rows = ["company_id", "company_name", "company_currency_code"], []
        else:
            ph = ", ".join("?" for _ in principal.allowed_company_ids)
            _, c_cols, c_rows = engine.execute(
                f"SELECT company_id, company_name, company_currency_code FROM dim_company "
                f"WHERE company_id IN ({ph}) ORDER BY company_id",
                principal.allowed_company_ids,
                snapshot_id=snap_id,
            )

        if principal.allowed_sales_team_ids is None:
            _, t_cols, t_rows = engine.execute(
                "SELECT team_id, team_name FROM dim_sales_team ORDER BY team_id",
                snapshot_id=snap_id,
            )
        elif len(principal.allowed_sales_team_ids) == 0:
            t_cols, t_rows = ["team_id", "team_name"], []
        else:
            ph = ", ".join("?" for _ in principal.allowed_sales_team_ids)
            _, t_cols, t_rows = engine.execute(
                f"SELECT team_id, team_name FROM dim_sales_team "
                f"WHERE team_id IN ({ph}) ORDER BY team_id",
                principal.allowed_sales_team_ids,
                snapshot_id=snap_id,
            )

        _, cur_cols, cur_rows = engine.execute(
            "SELECT code, symbol FROM dim_currency WHERE active = true ORDER BY code",
            snapshot_id=snap_id,
        )
        _, _, bounds_rows = engine.execute(
            "SELECT MIN(order_date), MAX(order_date) FROM fact_sales_order_line",
            snapshot_id=snap_id,
        )
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    return {
        "snapshot_id": snap_id,
        "companies": rows_to_dicts(c_cols, c_rows),
        "teams": rows_to_dicts(t_cols, t_rows),
        "currencies": rows_to_dicts(cur_cols, cur_rows),
        "date_bounds": {
            "min": json_safe(bounds_rows[0][0]) if bounds_rows else None,
            "max": json_safe(bounds_rows[0][1]) if bounds_rows else None,
        },
    }


@router.get("/overview")
def sales_overview(
    principal: Annotated[Principal, Depends(require_permission("sales:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    company_id: Annotated[int | None, Query()] = None,
    team_id: Annotated[int | None, Query()] = None,
    reporting_currency: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    """Executive Sales Overview pinned to ONE snapshot_id for cross-widget consistency."""
    t0 = time.perf_counter()
    snap_id = engine.resolve_active_snapshot_id()
    if not snap_id:
        raise HTTPException(status_code=404, detail="No active snapshot published yet.")

    cte, params = build_sales_fx_cte(
        principal,
        reporting_currency=reporting_currency,
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        team_id=team_id,
    )

    show_margin = principal.has_permission("cost:read")
    margin_expr = (
        "COALESCE(SUM(CASE WHEN order_state = 'sale' THEN COALESCE(margin_converted, 0) ELSE 0 END), 0)"
        if show_margin
        else "NULL::DECIMAL(18, 4)"
    )

    try:
        _, k_cols, k_rows = engine.execute(
            f"""
            {cte}
            SELECT
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
                COALESCE(SUM(CASE WHEN order_state = 'sale' AND qty_ordered > 0
                    THEN untaxed_amount_converted * (qty_delivered / qty_ordered) ELSE 0 END), 0) AS delivered_value,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN invoiced_amount_converted ELSE 0 END), 0) AS invoiced_sales,
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count,
                COALESCE(
                    SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END)
                    / NULLIF(COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END), 0),
                    0
                ) AS avg_order_value,
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN partner_id END) AS active_customers,
                COUNT(DISTINCT CASE WHEN order_state = 'cancel' THEN order_id END) AS cancelled_orders,
                {margin_expr} AS estimated_margin,
                COALESCE(SUM(CASE WHEN fx_missing THEN 1 ELSE 0 END), 0) AS missing_fx_rates
            FROM sales_scoped
            """,
            params,
            snapshot_id=snap_id,
        )
        kpis = rows_to_dicts(k_cols, k_rows)[0]

        _, tr_cols, tr_rows = engine.execute(
            f"""
            {cte}
            SELECT
                strftime(order_date, '%Y-%m') AS month,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN invoiced_amount_converted ELSE 0 END), 0) AS invoiced_sales,
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count
            FROM sales_scoped
            GROUP BY 1
            ORDER BY 1
            """,
            params,
            snapshot_id=snap_id,
        )

        _, ch_cols, ch_rows = engine.execute(
            f"""
            {cte}
            SELECT
                team_id,
                team_name,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count
            FROM sales_scoped
            GROUP BY 1, 2
            ORDER BY confirmed_order_value DESC
            """,
            params,
            snapshot_id=snap_id,
        )

        _, cu_cols, cu_rows = engine.execute(
            f"""
            {cte}
            SELECT
                partner_id,
                customer_name,
                country_code,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
                COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count,
                MAX(CASE WHEN order_state = 'sale' THEN order_date END) AS last_order_date
            FROM sales_scoped
            GROUP BY 1, 2, 3
            ORDER BY confirmed_order_value DESC
            LIMIT 10
            """,
            params,
            snapshot_id=snap_id,
        )

        _, pr_cols, pr_rows = engine.execute(
            f"""
            {cte}
            SELECT
                product_id,
                sku,
                product_name,
                category_name,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
                COALESCE(SUM(CASE WHEN order_state = 'sale' THEN qty_ordered ELSE 0 END), 0) AS qty_ordered
            FROM sales_scoped
            WHERE product_id IS NOT NULL
            GROUP BY 1, 2, 3, 4
            ORDER BY confirmed_order_value DESC
            LIMIT 10
            """,
            params,
            snapshot_id=snap_id,
        )
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    # Optional previous-period delta when both date_from and date_to are supplied
    previous_period_delta: float | None = None
    if date_from and date_to:
        span_days = (date_to - date_from).days + 1
        prev_to = date_from - timedelta(days=1)
        prev_from = prev_to - timedelta(days=span_days - 1)
        p_cte, p_params = build_sales_fx_cte(
            principal,
            reporting_currency=reporting_currency,
            date_from=prev_from,
            date_to=prev_to,
            company_id=company_id,
            team_id=team_id,
        )
        _, _, prev_rows = engine.execute(
            f"""
            {p_cte}
            SELECT COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0)
            FROM sales_scoped
            """,
            p_params,
            snapshot_id=snap_id,
        )
        prev_val = float(prev_rows[0][0] or 0)
        curr_val = float(kpis["confirmed_order_value"] or 0)
        if prev_val > 0:
            previous_period_delta = round(((curr_val - prev_val) / prev_val) * 100.0, 2)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "snapshot_id": snap_id,
        "execution_ms": elapsed_ms,
        "reporting_currency": reporting_currency.upper()
        if reporting_currency
        else "COMPANY_NATIVE",
        "show_margin": show_margin,
        "previous_period_delta_pct": previous_period_delta,
        "kpis": kpis,
        "monthly_trend": rows_to_dicts(tr_cols, tr_rows),
        "by_channel": rows_to_dicts(ch_cols, ch_rows),
        "top_customers": rows_to_dicts(cu_cols, cu_rows),
        "top_products": rows_to_dicts(pr_cols, pr_rows),
    }


@router.get("/customers/{partner_id}")
def customer_story(
    partner_id: int,
    principal: Annotated[Principal, Depends(require_permission("sales:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    reporting_currency: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    """Focused Customer Story drill-down (RLS-enforced)."""
    snap_id = engine.resolve_active_snapshot_id()
    if not snap_id:
        raise HTTPException(status_code=404, detail="No active snapshot published yet.")

    cte, params = build_sales_fx_cte(
        principal, reporting_currency=reporting_currency, partner_id=partner_id
    )
    _, s_cols, s_rows = engine.execute(
        f"""
        {cte}
        SELECT
            MAX(customer_name) AS customer_name,
            MAX(country_code) AS country_code,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN invoiced_amount_converted ELSE 0 END), 0) AS invoiced_sales,
            COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count,
            COALESCE(
                SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END)
                / NULLIF(COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END), 0), 0
            ) AS avg_order_value,
            MAX(CASE WHEN order_state = 'sale' THEN order_date END) AS last_order_date
        FROM sales_scoped
        """,
        params,
        snapshot_id=snap_id,
    )
    summary = rows_to_dicts(s_cols, s_rows)[0]
    if summary["customer_name"] is None:
        raise HTTPException(status_code=404, detail="Customer not found in permitted scope.")

    _, tr_cols, tr_rows = engine.execute(
        f"""
        {cte}
        SELECT
            strftime(order_date, '%Y-%m') AS month,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
            COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count
        FROM sales_scoped
        GROUP BY 1
        ORDER BY 1
        """,
        params,
        snapshot_id=snap_id,
    )
    _, pr_cols, pr_rows = engine.execute(
        f"""
        {cte}
        SELECT
            product_id, sku, product_name, category_name,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN qty_ordered ELSE 0 END), 0) AS qty_ordered
        FROM sales_scoped
        WHERE product_id IS NOT NULL
        GROUP BY 1, 2, 3, 4
        ORDER BY confirmed_order_value DESC
        LIMIT 10
        """,
        params,
        snapshot_id=snap_id,
    )
    _, ord_cols, ord_rows = engine.execute(
        f"""
        {cte}
        SELECT sale_line_id, order_name, order_date, order_state, product_name,
               qty_ordered, untaxed_amount_converted AS amount
        FROM sales_scoped
        ORDER BY order_date DESC, sale_line_id DESC
        LIMIT 25
        """,
        params,
        snapshot_id=snap_id,
    )

    _, _, ref_max_rows = engine.execute(
        "SELECT MAX(order_date) FROM fact_sales_order_line", snapshot_id=snap_id
    )
    ref_max = ref_max_rows[0][0]
    last_dt = s_rows[0][6]
    days_since_last = (ref_max - last_dt).days if (ref_max and last_dt) else None

    return {
        "snapshot_id": snap_id,
        "partner_id": partner_id,
        "reporting_currency": reporting_currency.upper()
        if reporting_currency
        else "COMPANY_NATIVE",
        "days_since_last_order": days_since_last,
        "summary": summary,
        "monthly_trend": rows_to_dicts(tr_cols, tr_rows),
        "top_products": rows_to_dicts(pr_cols, pr_rows),
        "recent_lines": rows_to_dicts(ord_cols, ord_rows),
    }


@router.get("/products/{product_id}")
def product_story(
    product_id: int,
    principal: Annotated[Principal, Depends(require_permission("sales:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    reporting_currency: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    """Focused Product Story drill-down (RLS-enforced)."""
    snap_id = engine.resolve_active_snapshot_id()
    if not snap_id:
        raise HTTPException(status_code=404, detail="No active snapshot published yet.")

    cte, params = build_sales_fx_cte(
        principal, reporting_currency=reporting_currency, product_id=product_id
    )
    _, s_cols, s_rows = engine.execute(
        f"""
        {cte}
        SELECT
            MAX(product_name) AS product_name,
            MAX(sku) AS sku,
            MAX(category_path) AS category_path,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN qty_ordered ELSE 0 END), 0) AS qty_ordered,
            COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN order_id END) AS order_count,
            COUNT(DISTINCT CASE WHEN order_state = 'sale' THEN partner_id END) AS customer_count
        FROM sales_scoped
        """,
        params,
        snapshot_id=snap_id,
    )
    summary = rows_to_dicts(s_cols, s_rows)[0]
    if summary["product_name"] is None:
        raise HTTPException(status_code=404, detail="Product not found in permitted scope.")

    _, tr_cols, tr_rows = engine.execute(
        f"""
        {cte}
        SELECT
            strftime(order_date, '%Y-%m') AS month,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN qty_ordered ELSE 0 END), 0) AS qty_ordered
        FROM sales_scoped
        GROUP BY 1
        ORDER BY 1
        """,
        params,
        snapshot_id=snap_id,
    )
    _, cu_cols, cu_rows = engine.execute(
        f"""
        {cte}
        SELECT
            partner_id, customer_name, country_code,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN untaxed_amount_converted ELSE 0 END), 0) AS confirmed_order_value,
            COALESCE(SUM(CASE WHEN order_state = 'sale' THEN qty_ordered ELSE 0 END), 0) AS qty_ordered
        FROM sales_scoped
        GROUP BY 1, 2, 3
        ORDER BY confirmed_order_value DESC
        LIMIT 10
        """,
        params,
        snapshot_id=snap_id,
    )

    return {
        "snapshot_id": snap_id,
        "product_id": product_id,
        "reporting_currency": reporting_currency.upper()
        if reporting_currency
        else "COMPANY_NATIVE",
        "summary": summary,
        "monthly_trend": rows_to_dicts(tr_cols, tr_rows),
        "top_customers": rows_to_dicts(cu_cols, cu_rows),
    }
