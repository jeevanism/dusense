"""End-to-end Release 0.2 FastAPI tests: Auth, RBAC, Overview, Story, DataGrid & Export."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_query_engine
from dusense.core.security import hash_password, verify_password
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.db.system_db import Base, Role, User, get_db_session, seed_defaults
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import publish_snapshot
from dusense.etl.synthetic import generate_synthetic_bronze
from dusense.main import app


def test_argon2_hash_roundtrip() -> None:
    hashed = hash_password("S3cur3-Pass!")
    assert hashed != "S3cur3-Pass!"
    assert verify_password("S3cur3-Pass!", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_auth_sales_story_datagrid_and_export_flow(tmp_path: Path) -> None:
    # Build synthetic analytical snapshot
    settings = Settings(
        data_dir=tmp_path / "data",
        source_name="api-test",
        secret_key="test-secret-key-at-least-32-bytes-long",
        admin_email="admin@dusense.local",
        admin_password="AdminPassword!1",
    )
    generate_synthetic_bronze(settings.bronze_dir, sales_lines=1_000, mrp_orders=100)
    staging = settings.staging_dir / "snap-api-1"
    counts = build_marts_duckdb(settings.bronze_dir, staging / "marts.duckdb")
    publish_snapshot(settings.source_root, staging, "snap-api-1", counts, retention=2)

    # Isolated test metadata DB (production & Compose always use PostgreSQL dusense_system)
    test_db_url = f"sqlite:///{(tmp_path / 'test_meta.db').as_posix()}"
    engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with session_factory() as db:
        seed_defaults(db, settings.admin_email, settings.admin_password)
        viewer_role = db.query(Role).filter_by(name="Viewer").one()
        db.add(
            User(
                email="viewer@dusense.local",
                full_name="Read Only Viewer",
                password_hash=hash_password("ViewerPass!1"),
                role_id=viewer_role.id,
                is_active=True,
                allowed_company_ids=[1],
                allowed_sales_team_ids=[1],
            )
        )
        db.commit()

    query_engine = DuckDBQueryEngine(settings)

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

        # Unauthenticated request rejected
        assert client.get("/api/v1/sales/overview").status_code == 401

        # Admin login -> full access
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@dusense.local", "password": "AdminPassword!1"},
        )
        assert login_res.status_code == 200
        assert client.get("/api/v1/auth/me").json()["role_name"] == "Admin"

        ov = client.get("/api/v1/sales/overview?reporting_currency=USD")
        assert ov.status_code == 200
        ov_body = ov.json()
        assert ov_body["snapshot_id"] == "snap-api-1"
        assert ov_body["show_margin"] is True
        assert ov_body["kpis"]["confirmed_order_value"] > 0
        assert len(ov_body["top_customers"]) > 0
        assert len(ov_body["top_products"]) > 0

        # Customer Story & Product Story
        first_partner = ov_body["top_customers"][0]["partner_id"]
        cust = client.get(f"/api/v1/sales/customers/{first_partner}")
        assert cust.status_code == 200
        assert cust.json()["partner_id"] == first_partner

        first_product = ov_body["top_products"][0]["product_id"]
        prod = client.get(f"/api/v1/sales/products/{first_product}")
        assert prod.status_code == 200
        assert prod.json()["product_id"] == first_product

        # DataGrid slice
        grid = client.post("/api/v1/datagrid/sales", json={"limit": 25, "offset": 0})
        assert grid.status_code == 200
        grid_body = grid.json()
        assert grid_body["total_rows"] == 1000
        assert len(grid_body["rows"]) == 25
        assert "margin_txn" in grid_body["columns"]

        # CSV & Parquet exports
        csv_res = client.post("/api/v1/exports/sales", json={"format": "csv", "max_rows": 50})
        assert csv_res.status_code == 200
        assert csv_res.headers["X-DuSense-Snapshot-Id"] == "snap-api-1"
        assert "order_name" in csv_res.text.splitlines()[0]

        pq_res = client.post("/api/v1/exports/sales", json={"format": "parquet", "max_rows": 50})
        assert pq_res.status_code == 200
        assert pq_res.content[:4] == b"PAR1"

        # Viewer login -> scoped RLS + forbidden export/rollback/margin
        client.post("/api/v1/auth/logout")
        v_login = client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@dusense.local", "password": "ViewerPass!1"},
        )
        assert v_login.status_code == 200
        assert client.post("/api/v1/exports/sales", json={"format": "csv"}).status_code == 403
        assert client.post("/api/v1/system/rollback/snap-api-1").status_code == 403
        v_grid = client.post("/api/v1/datagrid/sales", json={"limit": 50}).json()
        assert "margin_txn" not in v_grid["columns"]
        assert all(r["company_id"] == 1 and r["team_id"] == 1 for r in v_grid["rows"])
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
