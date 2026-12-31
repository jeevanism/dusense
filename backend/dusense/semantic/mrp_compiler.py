"""Parameterized DuckDB SQL compiler for Manufacturing (MRP) with RLS & ASOF JOIN FX."""

from __future__ import annotations

from datetime import date
from typing import Any

from dusense.core.security import Principal
from dusense.semantic.compiler import CompiledSQL
from dusense.semantic.validator import SemanticQuerySpec, validate_query_spec

MRP_BASE_COLUMNS: list[str] = [
    "production_id",
    "mo_name",
    "company_id",
    "company_name",
    "product_id",
    "product_name",
    "category_name",
    "sale_line_id",
    "state",
    "is_outdated_bom",
    "start_date",
    "finish_date",
    "deadline_date",
    "qty_planned",
    "qty_produced",
    "duration_expected_min",
    "duration_real_min",
    "scrap_qty",
    "is_on_time",
]

MRP_COST_COLUMNS: list[str] = [
    "component_cost_company",
    "scrap_value_company",
    "wo_cost_company",
    "extra_cost_company",
]

MRP_MOVE_BASE_COLUMNS: list[str] = [
    "move_id",
    "production_id",
    "company_id",
    "product_id",
    "product_name",
    "category_name",
    "move_date",
    "move_kind",
    "state",
    "is_scrap",
    "scrap_reasons",
    "qty_planned",
    "qty_done",
    "qty_done_base",
]

MRP_MOVE_COST_COLUMNS: list[str] = ["move_value_company"]


def build_mrp_rls_clauses(
    principal: Principal,
    alias: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    state: str | None = None,
    date_col: str = "start_date",
) -> tuple[list[str], list[Any]]:
    """Deny-by-default RLS predicates for Manufacturing tables."""
    prefix = f"{alias}." if alias else ""
    clauses: list[str] = []
    params: list[Any] = []

    if principal.allowed_company_ids is not None:
        if len(principal.allowed_company_ids) == 0:
            clauses.append("1 = 0")
        else:
            ph = ", ".join("?" for _ in principal.allowed_company_ids)
            clauses.append(f"{prefix}company_id IN ({ph})")
            params.extend(principal.allowed_company_ids)

    if date_from is not None:
        clauses.append(f"{prefix}{date_col} >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append(f"{prefix}{date_col} <= ?")
        params.append(date_to)
    if company_id is not None:
        clauses.append(f"{prefix}company_id = ?")
        params.append(company_id)
    if state:
        clauses.append(f"{prefix}state = ?")
        params.append(state)

    return clauses, params


def build_mrp_fx_cte(
    principal: Principal,
    reporting_currency: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    state: str | None = None,
    production_id: int | None = None,
) -> tuple[str, list[Any]]:
    """Build `mrp_scoped` CTE with RLS and optional ASOF JOIN reporting currency conversion."""
    clauses, params = build_mrp_rls_clauses(
        principal,
        alias="m",
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        state=state,
    )
    if production_id is not None:
        clauses.append("m.production_id = ?")
        params.append(production_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    if not reporting_currency:
        cte = f"""
        WITH mrp_scoped AS (
            SELECT
                m.*,
                m.component_cost_company AS component_cost_converted,
                m.scrap_value_company AS scrap_value_converted,
                m.wo_cost_company AS wo_cost_converted,
                m.extra_cost_company AS extra_cost_converted,
                false AS fx_missing
            FROM fact_mrp_production m
            {where_sql}
        )
        """
        return cte, params

    fx_params: list[Any] = [reporting_currency.upper(), *params]
    factor = (
        "CASE WHEN m.company_currency_id = tc.currency_id THEN 1.0 "
        "ELSE tr.rate / NULLIF(cr.rate, 0) END"
    )
    cte = f"""
    WITH target_cur AS (
        SELECT currency_id FROM dim_currency WHERE UPPER(code) = ? LIMIT 1
    ),
    global_rates AS (
        SELECT currency_id, rate_date, rate
        FROM dim_currency_rate
        WHERE company_id IS NULL
        ORDER BY currency_id, rate_date
    ),
    mrp_scoped AS (
        SELECT
            m.*,
            CAST(m.component_cost_company * ({factor}) AS DECIMAL(18, 4)) AS component_cost_converted,
            CAST(m.scrap_value_company * ({factor}) AS DECIMAL(18, 4)) AS scrap_value_converted,
            CAST(m.wo_cost_company * ({factor}) AS DECIMAL(18, 4)) AS wo_cost_converted,
            CAST(m.extra_cost_company * ({factor}) AS DECIMAL(18, 4)) AS extra_cost_converted,
            (
                m.company_currency_id != tc.currency_id
                AND (tr.rate IS NULL OR cr.rate IS NULL OR cr.rate = 0)
            ) AS fx_missing
        FROM fact_mrp_production m
        CROSS JOIN target_cur tc
        ASOF LEFT JOIN global_rates cr
            ON cr.currency_id = m.company_currency_id AND cr.rate_date <= m.start_date
        ASOF LEFT JOIN global_rates tr
            ON tr.currency_id = tc.currency_id AND tr.rate_date <= m.start_date
        {where_sql}
    )
    """
    return cte, fx_params


def compile_mrp_semantic_query(spec: SemanticQuerySpec, principal: Principal) -> CompiledSQL:
    model = validate_query_spec(spec, principal)
    cte, params = build_mrp_fx_cte(
        principal,
        reporting_currency=spec.reporting_currency,
        date_from=spec.date_from,
        date_to=spec.date_to,
        company_id=spec.company_id,
        state=spec.order_state,
    )
    select_parts: list[str] = []
    group_indices: list[str] = []
    for idx, dim in enumerate(spec.dimensions, start=1):
        select_parts.append(f'{model["dimensions"][dim]["sql"]} AS "{dim}"')
        group_indices.append(str(idx))
    for mid in spec.metrics:
        select_parts.append(f'{model["metrics"][mid]["sql"]} AS "{mid}"')

    group_sql = f"GROUP BY {', '.join(group_indices)}" if group_indices else ""
    order_sql = f"ORDER BY {', '.join(group_indices)}" if group_indices else ""
    sql = f"{cte} SELECT {', '.join(select_parts)} FROM mrp_scoped {group_sql} {order_sql} LIMIT ?"
    params.append(spec.limit)
    return CompiledSQL(sql=sql, params=params, reporting_currency=spec.reporting_currency)


def permitted_mrp_columns(principal: Principal) -> list[str]:
    cols = list(MRP_BASE_COLUMNS)
    if principal.has_permission("cost:read"):
        cols.extend(MRP_COST_COLUMNS)
    return cols


def permitted_mrp_move_columns(principal: Principal) -> list[str]:
    cols = list(MRP_MOVE_BASE_COLUMNS)
    if principal.has_permission("cost:read"):
        cols.extend(MRP_MOVE_COST_COLUMNS)
    return cols


def compile_mrp_datagrid(
    principal: Principal,
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    state: str | None = None,
    only_outdated_bom: bool = False,
    search: str | None = None,
    sort_by: str = "start_date",
    sort_dir: str = "desc",
    limit: int = 100,
    offset: int = 0,
    include_pagination: bool = True,
) -> tuple[list[str], str, list[Any], str, list[Any]]:
    cols = permitted_mrp_columns(principal)
    if sort_by not in cols:
        sort_by = "start_date"
    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

    clauses, params = build_mrp_rls_clauses(
        principal,
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        state=state,
    )
    if only_outdated_bom:
        clauses.append("is_outdated_bom = true")
    if search and search.strip():
        pat = f"%{search.strip()}%"
        clauses.append("(mo_name ILIKE ? OR product_name ILIKE ? OR category_name ILIKE ?)")
        params.extend([pat, pat, pat])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    select_list = ", ".join(f'"{c}"' for c in cols)
    count_sql = f"SELECT COUNT(*) FROM fact_mrp_production {where_sql}"
    data_sql = (
        f"SELECT {select_list} FROM fact_mrp_production {where_sql} "
        f'ORDER BY "{sort_by}" {direction}, production_id DESC'
    )
    data_params = list(params)
    if include_pagination:
        data_sql += " LIMIT ? OFFSET ?"
        data_params.extend([limit, offset])
    return cols, data_sql, data_params, count_sql, list(params)


def compile_mrp_moves_datagrid(
    principal: Principal,
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    only_scrap: bool = False,
    search: str | None = None,
    sort_by: str = "move_date",
    sort_dir: str = "desc",
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[str], str, list[Any], str, list[Any]]:
    cols = permitted_mrp_move_columns(principal)
    if sort_by not in cols:
        sort_by = "move_date"
    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

    clauses, params = build_mrp_rls_clauses(
        principal,
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        date_col="move_date",
    )
    if only_scrap:
        clauses.append("is_scrap = true")
    if search and search.strip():
        pat = f"%{search.strip()}%"
        clauses.append("(product_name ILIKE ? OR COALESCE(scrap_reasons, '') ILIKE ?)")
        params.extend([pat, pat])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    select_list = ", ".join(f'"{c}"' for c in cols)
    count_sql = f"SELECT COUNT(*) FROM fact_mrp_component_move {where_sql}"
    data_sql = (
        f"SELECT {select_list} FROM fact_mrp_component_move {where_sql} "
        f'ORDER BY "{sort_by}" {direction}, move_id DESC LIMIT ? OFFSET ?'
    )
    data_params = [*params, limit, offset]
    return cols, data_sql, data_params, count_sql, list(params)
