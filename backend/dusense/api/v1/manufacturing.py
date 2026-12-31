"""Manufacturing (MRP) Analytics endpoints — Core (0.3a) & Advanced Costing (0.3b)."""

from __future__ import annotations

import time
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from dusense.api.v1.serializers import json_safe, rows_to_dicts
from dusense.core.deps import get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine, QueryPoolBusyError
from dusense.semantic.mrp_compiler import build_mrp_fx_cte, compile_mrp_semantic_query
from dusense.semantic.validator import (
    SemanticPermissionError,
    SemanticQuerySpec,
    SemanticValidationError,
)

router = APIRouter(prefix="/api/v1/mrp", tags=["manufacturing"])


class MrpQueryRequest(BaseModel):
    metrics: list[str]
    dimensions: list[str] = []
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    state: str | None = None
    reporting_currency: str | None = None
    limit: int = 500


@router.post("/query")
def run_mrp_query(
    payload: MrpQueryRequest,
    principal: Annotated[Principal, Depends(require_permission("mrp:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
) -> dict[str, object]:
    spec = SemanticQuerySpec(
        model="mrp_production",
        metrics=payload.metrics,
        dimensions=payload.dimensions,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        order_state=payload.state,
        reporting_currency=payload.reporting_currency,
        limit=payload.limit,
    )
    try:
        compiled = compile_mrp_semantic_query(spec, principal)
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

    return {
        "snapshot_id": snap_id,
        "execution_ms": round((time.perf_counter() - t0) * 1000, 2),
        "reporting_currency": compiled.reporting_currency,
        "columns": cols,
        "rows": rows_to_dicts(cols, rows),
    }


@router.get("/filters")
def get_mrp_filters(
    principal: Annotated[Principal, Depends(require_permission("mrp:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
) -> dict[str, object]:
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

    _, cur_cols, cur_rows = engine.execute(
        "SELECT code, symbol FROM dim_currency WHERE active = true ORDER BY code",
        snapshot_id=snap_id,
    )
    _, _, b_rows = engine.execute(
        "SELECT MIN(start_date), MAX(start_date) FROM fact_mrp_production",
        snapshot_id=snap_id,
    )
    return {
        "snapshot_id": snap_id,
        "companies": rows_to_dicts(c_cols, c_rows),
        "currencies": rows_to_dicts(cur_cols, cur_rows),
        "date_bounds": {
            "min": json_safe(b_rows[0][0]) if b_rows else None,
            "max": json_safe(b_rows[0][1]) if b_rows else None,
        },
    }


@router.get("/overview")
def mrp_overview(
    principal: Annotated[Principal, Depends(require_permission("mrp:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    company_id: Annotated[int | None, Query()] = None,
    state: Annotated[str | None, Query()] = None,
    reporting_currency: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    """Manufacturing Overview pinned to ONE snapshot_id (Advanced costs gated by cost:read)."""
    t0 = time.perf_counter()
    snap_id = engine.resolve_active_snapshot_id()
    if not snap_id:
        raise HTTPException(status_code=404, detail="No active snapshot published yet.")

    show_costs = principal.has_permission("cost:read")
    cte, params = build_mrp_fx_cte(
        principal,
        reporting_currency=reporting_currency,
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        state=state,
    )

    cost_select = (
        """
        COALESCE(SUM(component_cost_converted), 0) AS component_cost,
        COALESCE(SUM(scrap_value_converted), 0) AS scrap_value,
        COALESCE(SUM(wo_cost_converted), 0) AS wo_cost,
        COALESCE(
            SUM(component_cost_converted + wo_cost_converted + extra_cost_converted)
            / NULLIF(SUM(CASE WHEN state = 'done' THEN qty_produced ELSE 0 END), 0),
            0
        ) AS unit_mfg_cost
        """
        if show_costs
        else """
        NULL::DECIMAL(18, 4) AS component_cost,
        NULL::DECIMAL(18, 4) AS scrap_value,
        NULL::DECIMAL(18, 4) AS wo_cost,
        NULL::DECIMAL(18, 4) AS unit_mfg_cost
        """
    )

    try:
        _, k_cols, k_rows = engine.execute(
            f"""
            {cte}
            SELECT
                COUNT(*) AS mo_count,
                COALESCE(SUM(qty_planned), 0) AS qty_planned,
                COALESCE(SUM(qty_produced), 0) AS qty_produced,
                COALESCE(
                    100.0 * SUM(CASE WHEN is_on_time = true THEN 1 ELSE 0 END)
                    / NULLIF(SUM(CASE WHEN is_on_time IS NOT NULL THEN 1 ELSE 0 END), 0),
                    0
                ) AS on_time_rate_pct,
                COALESCE(SUM(scrap_qty), 0) AS scrap_qty,
                COALESCE(SUM(CASE WHEN is_outdated_bom THEN 1 ELSE 0 END), 0) AS outdated_bom_count,
                COALESCE(SUM(CASE WHEN sale_line_id IS NOT NULL THEN 1 ELSE 0 END), 0) AS linked_to_sale_count,
                COALESCE(SUM(CASE WHEN fx_missing THEN 1 ELSE 0 END), 0) AS missing_fx_rates,
                {cost_select}
            FROM mrp_scoped
            """,
            params,
            snapshot_id=snap_id,
        )
        kpis = rows_to_dicts(k_cols, k_rows)[0]

        _, tr_cols, tr_rows = engine.execute(
            f"""
            {cte}
            SELECT
                strftime(start_date, '%Y-%m') AS month,
                COUNT(*) AS mo_count,
                COALESCE(SUM(qty_produced), 0) AS qty_produced,
                COALESCE(SUM(scrap_qty), 0) AS scrap_qty
            FROM mrp_scoped
            GROUP BY 1
            ORDER BY 1
            """,
            params,
            snapshot_id=snap_id,
        )

        _, st_cols, st_rows = engine.execute(
            f"""
            {cte}
            SELECT state, COUNT(*) AS mo_count, COALESCE(SUM(qty_produced), 0) AS qty_produced
            FROM mrp_scoped
            GROUP BY state
            ORDER BY mo_count DESC
            """,
            params,
            snapshot_id=snap_id,
        )

        _, wc_cols, wc_rows = engine.execute(
            f"""
            {cte}
            SELECT
                wo.workcenter_name,
                COUNT(*) AS workorder_count,
                COALESCE(SUM(wo.duration_expected_min), 0) AS expected_min,
                COALESCE(SUM(wo.duration_real_min), 0) AS real_min
            FROM fact_mrp_workorder wo
            INNER JOIN mrp_scoped m ON wo.production_id = m.production_id
            GROUP BY wo.workcenter_name
            ORDER BY real_min DESC
            LIMIT 10
            """,
            params,
            snapshot_id=snap_id,
        )

        _, sc_cols, sc_rows = engine.execute(
            f"""
            {cte}
            SELECT
                COALESCE(cm.scrap_reasons, 'Unspecified') AS reason,
                COUNT(*) AS move_count,
                COALESCE(SUM(cm.qty_done), 0) AS scrap_qty
            FROM fact_mrp_component_move cm
            INNER JOIN mrp_scoped m ON cm.production_id = m.production_id
            WHERE cm.is_scrap = true
            GROUP BY 1
            ORDER BY scrap_qty DESC
            LIMIT 8
            """,
            params,
            snapshot_id=snap_id,
        )

        _, rec_cols, rec_rows = engine.execute(
            f"""
            {cte}
            SELECT
                production_id, mo_name, company_name, product_name, state,
                start_date, deadline_date, qty_planned, qty_produced,
                scrap_qty, is_on_time, is_outdated_bom, sale_line_id
            FROM mrp_scoped
            ORDER BY start_date DESC, production_id DESC
            LIMIT 12
            """,
            params,
            snapshot_id=snap_id,
        )
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    return {
        "snapshot_id": snap_id,
        "execution_ms": round((time.perf_counter() - t0) * 1000, 2),
        "reporting_currency": reporting_currency.upper()
        if reporting_currency
        else "COMPANY_NATIVE",
        "show_costs": show_costs,
        "kpis": kpis,
        "monthly_trend": rows_to_dicts(tr_cols, tr_rows),
        "by_state": rows_to_dicts(st_cols, st_rows),
        "workcenter_load": rows_to_dicts(wc_cols, wc_rows),
        "scrap_by_reason": rows_to_dicts(sc_cols, sc_rows),
        "recent_orders": rows_to_dicts(rec_cols, rec_rows),
    }


@router.get("/orders/{production_id}")
def mo_detail(
    production_id: int,
    principal: Annotated[Principal, Depends(require_permission("mrp:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    reporting_currency: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    """MO Detail Story: header, optional Sales Order traceability, moves/scrap & work orders."""
    snap_id = engine.resolve_active_snapshot_id()
    if not snap_id:
        raise HTTPException(status_code=404, detail="No active snapshot published yet.")

    show_costs = principal.has_permission("cost:read")
    cte, params = build_mrp_fx_cte(
        principal,
        reporting_currency=reporting_currency,
        production_id=production_id,
    )
    cost_cols = (
        "component_cost_converted AS component_cost, scrap_value_converted AS scrap_value, "
        "wo_cost_converted AS wo_cost, extra_cost_converted AS extra_cost"
        if show_costs
        else "NULL::DECIMAL(18,4) AS component_cost, NULL::DECIMAL(18,4) AS scrap_value, "
        "NULL::DECIMAL(18,4) AS wo_cost, NULL::DECIMAL(18,4) AS extra_cost"
    )
    _, h_cols, h_rows = engine.execute(
        f"""
        {cte}
        SELECT
            production_id, mo_name, company_id, company_name, product_id, product_name,
            category_name, sale_line_id, state, is_outdated_bom, is_on_time,
            start_date, finish_date, deadline_date, qty_planned, qty_produced,
            duration_expected_min, duration_real_min, scrap_qty, {cost_cols}
        FROM mrp_scoped
        LIMIT 1
        """,
        params,
        snapshot_id=snap_id,
    )
    if not h_rows:
        raise HTTPException(
            status_code=404, detail="Manufacturing Order not found in permitted scope."
        )
    header = rows_to_dicts(h_cols, h_rows)[0]

    # Optional Sales Order traceability via mrp_production.sale_line_id (gated by sales:read!)
    linked_sale: dict[str, object] | None = None
    sale_line_id = header.get("sale_line_id")
    if sale_line_id is not None and principal.has_permission("sales:read"):
        _, s_cols, s_rows = engine.execute(
            """
            SELECT sale_line_id, order_id, order_name, partner_id, customer_name,
                   order_date, order_state, qty_ordered
            FROM fact_sales_order_line
            WHERE sale_line_id = ? AND company_id = ?
            LIMIT 1
            """,
            [sale_line_id, header["company_id"]],
            snapshot_id=snap_id,
        )
        if s_rows:
            linked_sale = rows_to_dicts(s_cols, s_rows)[0]

    move_cost_col = (
        "move_value_company" if show_costs else "NULL::DECIMAL(18,4) AS move_value_company"
    )
    _, m_cols, m_rows = engine.execute(
        f"""
        SELECT move_id, product_name, category_name, move_kind, state, is_scrap,
               scrap_reasons, move_date, qty_planned, qty_done, qty_done_base, {move_cost_col}
        FROM fact_mrp_component_move
        WHERE production_id = ? AND company_id = ?
        ORDER BY is_scrap DESC, move_id
        """,
        [production_id, header["company_id"]],
        snapshot_id=snap_id,
    )

    wo_cost_col = (
        "workorder_cost_company" if show_costs else "NULL::DECIMAL(18,4) AS workorder_cost_company"
    )
    _, w_cols, w_rows = engine.execute(
        f"""
        SELECT workorder_id, workcenter_name, operation_name, state, qty_produced,
               duration_expected_min, duration_real_min, {wo_cost_col}
        FROM fact_mrp_workorder
        WHERE production_id = ?
        ORDER BY workorder_id
        """,
        [production_id],
        snapshot_id=snap_id,
    )

    return {
        "snapshot_id": snap_id,
        "reporting_currency": reporting_currency.upper()
        if reporting_currency
        else "COMPANY_NATIVE",
        "show_costs": show_costs,
        "order": header,
        "linked_sale": linked_sale,
        "moves": rows_to_dicts(m_cols, m_rows),
        "workorders": rows_to_dicts(w_cols, w_rows),
    }
