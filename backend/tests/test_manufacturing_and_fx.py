"""Release 0.3 tests: Manufacturing Core/Advanced, cost:read gating, RLS, traceability & FX."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_query_engine
from dusense.core.security import Principal, hash_password
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.db.system_db import Base, Role, User, get_db_session, seed_defaults
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import publish_snapshot
from dusense.etl.synthetic import generate_synthetic_bronze
from dusense.main import app
from dusense.semantic.mrp_compiler import (
    compile_mrp_datagrid,
    compile_mrp_moves_datagrid,
    compile_mrp_semantic_query,
)
from dusense.semantic.validator import SemanticPermissionError, SemanticQuerySpec


def _make_mrp_engine(tmp_path: Path) -> tuple[Settings, DuckDBQueryEngine]:
    settings = Settings(
        data_dir=tmp_path / "data",
        source_name="mrp-test",
        secret_key="test-secret-key-at-least-32-bytes-long",
        admin_email="admin@dusense.local",
        admin_password="AdminPassword!1",
    )
    generate_synthetic_bronze(settings.bronze_dir, sales_lines=1_200, mrp_orders=180)
    staging = settings.staging_dir / "snap-mrp-1"
    counts = build_marts_duckdb(settings.bronze_dir, staging / "marts.duckdb")
    publish_snapshot(settings.source_root, staging, "snap-mrp-1", counts, retention=2)
    return settings, DuckDBQueryEngine(settings)


def test_mrp_rls_and_cost_permission_gating(tmp_path: Path) -> None:
    _, engine = _make_mrp_engine(tmp_path)

    denied = Principal(
        user_id=9,
        email="d@test.local",
        full_name="Denied",
        role_name="Plant Head",
        permissions=frozenset({"mrp:read"}),
        allowed_company_ids=(),  # empty -> DENY ALL
        allowed_sales_team_ids=None,
    )
    q0 = compile_mrp_semantic_query(
        SemanticQuerySpec(model="mrp_production", metrics=["mo_count"]), denied
    )
    assert engine.execute(q0.sql, q0.params)[2][0][0] == 0

    no_cost = Principal(
        user_id=5,
        email="nc@test.local",
        full_name="No Cost Ops",
        role_name="Plant Head",
        permissions=frozenset({"mrp:read"}),
        allowed_company_ids=(1,),
        allowed_sales_team_ids=None,
    )
    with pytest.raises(SemanticPermissionError):
        compile_mrp_semantic_query(
            SemanticQuerySpec(model="mrp_production", metrics=["component_cost_company"]),
            no_cost,
        )

    cols, dsql, dparams, _, _ = compile_mrp_datagrid(no_cost, limit=25)
    assert "component_cost_company" not in cols
    assert "scrap_value_company" not in cols
    _, out_cols, out_rows = engine.execute(dsql, dparams)
    co_idx = out_cols.index("company_id")
    assert len(out_rows) > 0
    assert all(r[co_idx] == 1 for r in out_rows)

    mcols, _, _, _, _ = compile_mrp_moves_datagrid(no_cost, only_scrap=True)
    assert "move_value_company" not in mcols


def test_mrp_fx_conversion_and_api_flow(tmp_path: Path) -> None:
    settings, query_engine = _make_mrp_engine(tmp_path)

    # Check USD > GBP for GBP-base company 1 via ASOF JOIN
    exec_user = Principal(
        user_id=1,
        email="exec@test.local",
        full_name="Exec",
        role_name="Executive",
        permissions=frozenset({"mrp:read", "cost:read"}),
        allowed_company_ids=(1,),
        allowed_sales_team_ids=None,
    )
    gbp_q = compile_mrp_semantic_query(
        SemanticQuerySpec(
            model="mrp_production",
            metrics=["component_cost_company"],
            reporting_currency="GBP",
        ),
        exec_user,
    )
    usd_q = compile_mrp_semantic_query(
        SemanticQuerySpec(
            model="mrp_production",
            metrics=["component_cost_company"],
            reporting_currency="USD",
        ),
        exec_user,
    )
    gbp_cost = float(query_engine.execute(gbp_q.sql, gbp_q.params)[2][0][0])
    usd_cost = float(query_engine.execute(usd_q.sql, usd_q.params)[2][0][0])
    assert gbp_cost > 0
    assert usd_cost > gbp_cost

    # Isolated test metadata DB (prod/Compose always uses PostgreSQL dusense_system)
    test_db_url = f"sqlite:///{(tmp_path / 'mrp_meta.db').as_posix()}"
    sa_engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=sa_engine)
    session_factory = sessionmaker(bind=sa_engine, autoflush=False, expire_on_commit=False)

    with session_factory() as db:
        seed_defaults(db, settings.admin_email, settings.admin_password)
        sales_head_role = db.query(Role).filter_by(name="Sales Head").one()
        plant_role = db.query(Role).filter_by(name="Plant Head").one()
        db.add(
            User(
                email="sales@dusense.local",
                full_name="Sales Only",
                password_hash=hash_password("SalesPass!1"),
                role_id=sales_head_role.id,
                is_active=True,
                allowed_company_ids=[1],
                allowed_sales_team_ids=[1],
            )
        )
        db.add(
            User(
                email="plant@dusense.local",
                full_name="Plant Head",
                password_hash=hash_password("PlantPass!1"),
                role_id=plant_role.id,
                is_active=True,
                allowed_company_ids=[1],
                allowed_sales_team_ids=None,
            )
        )
        db.commit()

    def _override_db():
        s = session_factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_query_engine] = lambda: query_engine

    try:
        client = TestClient(app)

        # Sales-only user must receive 403 on MRP endpoints
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "sales@dusense.local", "password": "SalesPass!1"},
            ).status_code
            == 200
        )
        assert client.get("/api/v1/mrp/overview").status_code == 403
        assert client.post("/api/v1/datagrid/mrp", json={}).status_code == 403
        client.post("/api/v1/auth/logout")

        # Plant Head -> allowed company 1 + costs
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "plant@dusense.local", "password": "PlantPass!1"},
            ).status_code
            == 200
        )
        ov = client.get("/api/v1/mrp/overview?reporting_currency=USD")
        assert ov.status_code == 200
        body = ov.json()
        assert body["snapshot_id"] == "snap-mrp-1"
        assert body["show_costs"] is True
        assert body["kpis"]["mo_count"] > 0
        assert body["kpis"]["scrap_qty"] > 0
        assert body["kpis"]["component_cost"] > 0
        assert len(body["scrap_by_reason"]) > 0
        assert len(body["workcenter_load"]) > 0

        # MO Detail Story (find an MO with company_id=1)
        grid = client.post("/api/v1/datagrid/mrp", json={"limit": 20}).json()
        assert all(r["company_id"] == 1 for r in grid["rows"])
        mo_id = grid["rows"][0]["production_id"]
        detail = client.get(f"/api/v1/mrp/orders/{mo_id}")
        assert detail.status_code == 200
        assert detail.json()["order"]["production_id"] == mo_id
        assert len(detail.json()["moves"]) > 0
        assert len(detail.json()["workorders"]) > 0

        # Component & scrap moves grid
        moves = client.post("/api/v1/datagrid/mrp-moves", json={"only_scrap": True, "limit": 20})
        assert moves.status_code == 200
        assert all(r["is_scrap"] is True and r["company_id"] == 1 for r in moves.json()["rows"])

        # CSV & Parquet export
        csv_res = client.post("/api/v1/exports/mrp", json={"format": "csv", "max_rows": 30})
        assert csv_res.status_code == 200
        assert csv_res.headers["X-DuSense-Snapshot-Id"] == "snap-mrp-1"
        assert "mo_name" in csv_res.text.splitlines()[0]

        pq_res = client.post("/api/v1/exports/mrp", json={"format": "parquet", "max_rows": 30})
        assert pq_res.status_code == 200
        assert pq_res.content[:4] == b"PAR1"
    finally:
        app.dependency_overrides.clear()
        sa_engine.dispose()
