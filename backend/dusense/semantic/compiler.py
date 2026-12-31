"""Parameterized DuckDB SQL compiler with server-enforced RLS & ASOF JOIN FX conversion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from dusense.core.security import Principal
from dusense.semantic.validator import SemanticQuerySpec, validate_query_spec

DATAGRID_BASE_COLUMNS: list[str] = [
    "sale_line_id",
    "order_id",
    "order_name",
    "order_date",
    "order_state",
    "company_id",
    "company_name",
    "team_id",
    "team_name",
    "salesperson_name",
    "partner_id",
    "customer_name",
    "country_code",
    "product_id",
    "sku",
    "product_name",
    "category_name",
    "line_kind",
    "qty_ordered",
    "qty_delivered",
    "qty_invoiced",
    "discount_pct",
    "price_unit_txn",
    "untaxed_amount_company",
    "total_amount_company",
    "invoiced_amount_company",
]

DATAGRID_COST_COLUMNS: list[str] = [
    "margin_txn",
    "purchase_price_txn",
]

ALLOWED_SORT_COLUMNS: frozenset[str] = frozenset(DATAGRID_BASE_COLUMNS + DATAGRID_COST_COLUMNS)


@dataclass(frozen=True)
class CompiledSQL:
    sql: str
    params: list[Any]
    reporting_currency: str | None


def build_sales_rls_clauses(
    principal: Principal,
    alias: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    team_id: int | None = None,
    order_state: str | None = None,
) -> tuple[list[str], list[Any]]:
    """Build unconditional server-side RLS + optional user filter WHERE predicates.

    Deny-by-default:
    - ``allowed_*_ids is None`` -> unrestricted
    - ``allowed_*_ids == ()``   -> injects ``1 = 0`` (0 rows)
    """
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

    if principal.allowed_sales_team_ids is not None:
        if len(principal.allowed_sales_team_ids) == 0:
            clauses.append("1 = 0")
        else:
            ph = ", ".join("?" for _ in principal.allowed_sales_team_ids)
            clauses.append(f"{prefix}team_id IN ({ph})")
            params.extend(principal.allowed_sales_team_ids)

    if date_from is not None:
        clauses.append(f"{prefix}order_date >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append(f"{prefix}order_date <= ?")
        params.append(date_to)
    if company_id is not None:
        clauses.append(f"{prefix}company_id = ?")
        params.append(company_id)
    if team_id is not None:
        clauses.append(f"{prefix}team_id = ?")
        params.append(team_id)
    if order_state:
        clauses.append(f"{prefix}order_state = ?")
        params.append(order_state)

    return clauses, params


def build_sales_fx_cte(
    principal: Principal,
    reporting_currency: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    team_id: int | None = None,
    order_state: str | None = None,
    partner_id: int | None = None,
    product_id: int | None = None,
) -> tuple[str, list[Any]]:
    """Build a CTE `sales_scoped` with RLS applied and optional ASOF JOIN FX conversion."""
    clauses, params = build_sales_rls_clauses(
        principal,
        alias="f",
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        team_id=team_id,
        order_state=order_state,
    )
    if partner_id is not None:
        clauses.append("f.partner_id = ?")
        params.append(partner_id)
    if product_id is not None:
        clauses.append("f.product_id = ?")
        params.append(product_id)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    if not reporting_currency:
        cte = f"""
        WITH sales_scoped AS (
            SELECT
                f.*,
                f.untaxed_amount_company AS untaxed_amount_converted,
                f.invoiced_amount_company AS invoiced_amount_converted,
                f.margin_txn / COALESCE(NULLIF(f.order_currency_rate, 0), 1.0) AS margin_converted,
                false AS fx_missing
            FROM fact_sales_order_line f
            {where_sql}
        )
        """
        return cte, params

    # Reporting currency conversion using DuckDB ASOF LEFT JOIN against dim_currency_rate
    fx_params: list[Any] = [reporting_currency.upper(), *params]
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
    sales_scoped AS (
        SELECT
            f.*,
            CAST(
                f.untaxed_amount_company * (
                    CASE
                        WHEN f.company_currency_id = tc.currency_id THEN 1.0
                        ELSE tr.rate / NULLIF(cr.rate, 0)
                    END
                ) AS DECIMAL(18, 4)
            ) AS untaxed_amount_converted,
            CAST(
                f.invoiced_amount_company * (
                    CASE
                        WHEN f.company_currency_id = tc.currency_id THEN 1.0
                        ELSE tr.rate / NULLIF(cr.rate, 0)
                    END
                ) AS DECIMAL(18, 4)
            ) AS invoiced_amount_converted,
            CAST(
                (f.margin_txn / COALESCE(NULLIF(f.order_currency_rate, 0), 1.0)) * (
                    CASE
                        WHEN f.company_currency_id = tc.currency_id THEN 1.0
                        ELSE tr.rate / NULLIF(cr.rate, 0)
                    END
                ) AS DECIMAL(18, 4)
            ) AS margin_converted,
            (
                f.company_currency_id != tc.currency_id
                AND (tr.rate IS NULL OR cr.rate IS NULL OR cr.rate = 0)
            ) AS fx_missing
        FROM fact_sales_order_line f
        CROSS JOIN target_cur tc
        ASOF LEFT JOIN global_rates cr
            ON cr.currency_id = f.company_currency_id AND cr.rate_date <= f.order_date
        ASOF LEFT JOIN global_rates tr
            ON tr.currency_id = tc.currency_id AND tr.rate_date <= f.order_date
        {where_sql}
    )
    """
    return cte, fx_params


def compile_semantic_query(spec: SemanticQuerySpec, principal: Principal) -> CompiledSQL:
    """Validate and compile a SemanticQuerySpec into safe parameterized DuckDB SQL."""
    model = validate_query_spec(spec, principal)
    cte, params = build_sales_fx_cte(
        principal,
        reporting_currency=spec.reporting_currency,
        date_from=spec.date_from,
        date_to=spec.date_to,
        company_id=spec.company_id,
        team_id=spec.team_id,
        order_state=spec.order_state,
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
    sql = (
        f"{cte} SELECT {', '.join(select_parts)} FROM sales_scoped {group_sql} {order_sql} LIMIT ?"
    )
    params.append(spec.limit)
    return CompiledSQL(sql=sql, params=params, reporting_currency=spec.reporting_currency)


def permitted_datagrid_columns(principal: Principal) -> list[str]:
    cols = list(DATAGRID_BASE_COLUMNS)
    if principal.has_permission("cost:read"):
        cols.extend(DATAGRID_COST_COLUMNS)
    return cols


def compile_sales_datagrid(
    principal: Principal,
    date_from: date | None = None,
    date_to: date | None = None,
    company_id: int | None = None,
    team_id: int | None = None,
    order_state: str | None = None,
    search: str | None = None,
    sort_by: str = "order_date",
    sort_dir: str = "desc",
    limit: int = 100,
    offset: int = 0,
    include_pagination: bool = True,
) -> tuple[list[str], str, list[Any], str, list[Any]]:
    """Compile RLS-enforced DataGrid data + count SQL (shared with CSV/Parquet export!)."""
    cols = permitted_datagrid_columns(principal)
    if sort_by not in cols or sort_by not in ALLOWED_SORT_COLUMNS:
        sort_by = "order_date"
    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

    clauses, params = build_sales_rls_clauses(
        principal,
        date_from=date_from,
        date_to=date_to,
        company_id=company_id,
        team_id=team_id,
        order_state=order_state,
    )
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        clauses.append(
            "(order_name ILIKE ? OR customer_name ILIKE ? OR product_name ILIKE ? OR sku ILIKE ?)"
        )
        params.extend([pattern, pattern, pattern, pattern])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    select_list = ", ".join(f'"{c}"' for c in cols)
    count_sql = f"SELECT COUNT(*) FROM fact_sales_order_line {where_sql}"
    count_params = list(params)

    data_sql = (
        f"SELECT {select_list} FROM fact_sales_order_line {where_sql} "
        f'ORDER BY "{sort_by}" {direction}, sale_line_id DESC'
    )
    data_params = list(params)
    if include_pagination:
        data_sql += " LIMIT ? OFFSET ?"
        data_params.extend([limit, offset])

    return cols, data_sql, data_params, count_sql, count_params
