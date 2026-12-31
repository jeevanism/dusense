"""Tests for semantic layer allow-lists, RBAC, deny-by-default RLS & ASOF JOIN FX."""

from pathlib import Path

import pytest

from dusense.core.config import Settings
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import publish_snapshot
from dusense.etl.synthetic import generate_synthetic_bronze
from dusense.semantic.compiler import compile_sales_datagrid, compile_semantic_query
from dusense.semantic.validator import (
    SemanticPermissionError,
    SemanticQuerySpec,
    SemanticValidationError,
    list_permitted_catalog,
)


def _make_engine(tmp_path: Path) -> DuckDBQueryEngine:
    settings = Settings(data_dir=tmp_path / "data", source_name="rls-test")
    generate_synthetic_bronze(settings.bronze_dir, sales_lines=1_500, mrp_orders=120)
    staging = settings.staging_dir / "snap-rls"
    counts = build_marts_duckdb(settings.bronze_dir, staging / "marts.duckdb")
    publish_snapshot(settings.source_root, staging, "snap-rls", counts, retention=2)
    return DuckDBQueryEngine(settings)


def test_rls_deny_by_default_empty_scope_returns_zero_rows(tmp_path: Path) -> None:
    engine = _make_engine(tmp_path)
    locked_user = Principal(
        user_id=9,
        email="locked@test.local",
        full_name="Locked User",
        role_name="Viewer",
        permissions=frozenset({"sales:read"}),
        allowed_company_ids=(),  # empty -> DENY ALL
        allowed_sales_team_ids=None,
    )
    compiled = compile_semantic_query(
        SemanticQuerySpec(model="sales_order_lines", metrics=["order_count"]),
        locked_user,
    )
    _, _, rows = engine.execute(compiled.sql, compiled.params)
    assert rows[0][0] == 0

    _, data_sql, data_params, count_sql, count_params = compile_sales_datagrid(locked_user)
    assert engine.execute(count_sql, count_params)[2][0][0] == 0
    assert engine.execute(data_sql, data_params)[2] == []


def test_rls_company_and_team_isolation(tmp_path: Path) -> None:
    engine = _make_engine(tmp_path)
    exec_user = Principal(
        user_id=1,
        email="exec@test.local",
        full_name="Exec",
        role_name="Executive",
        permissions=frozenset({"sales:read", "cost:read"}),
        allowed_company_ids=None,
        allowed_sales_team_ids=None,
    )
    sales_head = Principal(
        user_id=2,
        email="head@test.local",
        full_name="Sales Head",
        role_name="Sales Head",
        permissions=frozenset({"sales:read"}),
        allowed_company_ids=(1,),
        allowed_sales_team_ids=(1,),
    )

    c_all = compile_semantic_query(
        SemanticQuerySpec(model="sales_order_lines", metrics=["order_count"]), exec_user
    )
    c_scoped = compile_semantic_query(
        SemanticQuerySpec(model="sales_order_lines", metrics=["order_count"]), sales_head
    )
    total_orders = engine.execute(c_all.sql, c_all.params)[2][0][0]
    scoped_orders = engine.execute(c_scoped.sql, c_scoped.params)[2][0][0]
    assert 0 < scoped_orders < total_orders

    # DataGrid must return ONLY company_id=1 and team_id=1, and NO margin/purchase_price cols
    cols, data_sql, data_params, _, _ = compile_sales_datagrid(sales_head, limit=50)
    assert "margin_txn" not in cols
    assert "purchase_price_txn" not in cols
    _, out_cols, out_rows = engine.execute(data_sql, data_params)
    co_idx = out_cols.index("company_id")
    tm_idx = out_cols.index("team_id")
    assert len(out_rows) > 0
    assert all(r[co_idx] == 1 and r[tm_idx] == 1 for r in out_rows)


def test_cost_permission_gates_margin_metric(tmp_path: Path) -> None:
    _ = tmp_path
    no_cost = Principal(
        user_id=3,
        email="nocost@test.local",
        full_name="No Cost",
        role_name="Sales Head",
        permissions=frozenset({"sales:read"}),
        allowed_company_ids=(1,),
        allowed_sales_team_ids=None,
    )
    cat = list_permitted_catalog(no_cost)
    assert "confirmed_order_value" in cat["metrics"]
    assert "margin_value" not in cat["metrics"]
    assert "confirmed_revenue" not in cat["metrics"]

    with pytest.raises(SemanticPermissionError):
        compile_semantic_query(
            SemanticQuerySpec(model="sales_order_lines", metrics=["margin_value"]),
            no_cost,
        )

    with pytest.raises(SemanticValidationError):
        compile_semantic_query(
            SemanticQuerySpec(model="sales_order_lines", metrics=["confirmed_revenue"]),
            no_cost,
        )


def test_asof_join_reporting_currency_conversion(tmp_path: Path) -> None:
    engine = _make_engine(tmp_path)
    exec_user = Principal(
        user_id=1,
        email="exec@test.local",
        full_name="Exec",
        role_name="Executive",
        permissions=frozenset({"sales:read"}),
        allowed_company_ids=(1,),  # GBP base company
        allowed_sales_team_ids=None,
    )
    gbp_q = compile_semantic_query(
        SemanticQuerySpec(
            model="sales_order_lines",
            metrics=["confirmed_order_value"],
            reporting_currency="GBP",
        ),
        exec_user,
    )
    usd_q = compile_semantic_query(
        SemanticQuerySpec(
            model="sales_order_lines",
            metrics=["confirmed_order_value"],
            reporting_currency="USD",
        ),
        exec_user,
    )
    gbp_val = float(engine.execute(gbp_q.sql, gbp_q.params)[2][0][0])
    usd_val = float(engine.execute(usd_q.sql, usd_q.params)[2][0][0])
    # USD rate in synthetic data is ~1.22–1.32 per 1 GBP -> converted USD value must exceed GBP
    assert gbp_val > 0
    assert usd_val > gbp_val
