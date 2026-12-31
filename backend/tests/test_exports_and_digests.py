"""Release 0.5 tests: XLSX/PDF exports, RLS stripping, scheduled digests & audit logs."""

import io
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from dusense.api.v1 import digests as digests_router
from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_query_engine
from dusense.core.security import hash_password
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.db.system_db import Base, Role, User, get_db_session, seed_defaults
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import publish_snapshot
from dusense.etl.synthetic import generate_synthetic_bronze
from dusense.main import app


def test_xlsx_pdf_exports_digests_and_audit_logs(tmp_path: Path, monkeypatch) -> None:
    settings = Settings(
        data_dir=tmp_path / "data",
        source_name="r05-test",
        secret_key="test-secret-key-at-least-32-bytes-long",
        admin_email="admin@dusense.local",
        admin_password="AdminPassword!1",
        smtp_host="smtp.local",
    )
    generate_synthetic_bronze(settings.bronze_dir, sales_lines=800, mrp_orders=90)
    staging = settings.staging_dir / "snap-r05-1"
    counts = build_marts_duckdb(settings.bronze_dir, staging / "marts.duckdb")
    publish_snapshot(settings.source_root, staging, "snap-r05-1", counts, retention=2)

    test_db_url = f"sqlite:///{(tmp_path / 'r05_meta.db').as_posix()}"
    sa_engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=sa_engine)
    session_factory = sessionmaker(bind=sa_engine, autoflush=False, expire_on_commit=False)

    with session_factory() as db:
        seed_defaults(db, settings.admin_email, settings.admin_password)
        sales_role = db.query(Role).filter_by(name="Sales Head").one()
        db.add(
            User(
                email="saleshead@dusense.local",
                full_name="Sales Head",
                password_hash=hash_password("SalesPass!1"),
                role_id=sales_role.id,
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

    sent_slack: list[tuple[str, str, str]] = []
    sent_smtp: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        digests_router,
        "send_slack_digest",
        lambda url, title, text: sent_slack.append((url, title, text)),
    )
    monkeypatch.setattr(
        digests_router,
        "send_smtp_digest",
        lambda cfg, to, subj, body: sent_smtp.append((to, subj, body)),
    )

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_query_engine] = lambda: query_engine

    try:
        client = TestClient(app)

        # Sales Head: XLSX/PDF exports must enforce RLS & strip cost:read columns
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "saleshead@dusense.local", "password": "SalesPass!1"},
            ).status_code
            == 200
        )

        xlsx = client.post("/api/v1/exports/sales", json={"format": "xlsx", "max_rows": 40})
        assert xlsx.status_code == 200
        assert xlsx.headers["X-DuSense-Snapshot-Id"] == "snap-r05-1"
        wb = load_workbook(io.BytesIO(xlsx.content))
        ws = wb.active
        assert ws is not None
        header_vals = [str(c.value) for c in ws[3]]
        assert "Margin Txn" not in header_vals
        assert "Purchase Price Txn" not in header_vals

        pdf = client.post("/api/v1/exports/sales", json={"format": "pdf", "max_rows": 25})
        assert pdf.status_code == 200
        assert pdf.content[:5] == b"%PDF-"

        # Non-admin denied audit logs
        assert client.get("/api/v1/system/audit-logs").status_code == 403

        # Create & send Slack digest; verify webhook secret is masked in list response
        secret_hook = "https://hooks.slack.com/services/T000/B000/SUPERSECRETWEBHOOK"
        cd = client.post(
            "/api/v1/digests",
            json={
                "name": "Weekly Sales",
                "vertical": "sales",
                "channel": "slack",
                "recipient": secret_hook,
                "cron_expr": "0 8 * * 1",
            },
        )
        assert cd.status_code == 201
        did = cd.json()["id"]
        assert "SUPERSECRETWEBHOOK" not in cd.text

        listed = client.get("/api/v1/digests")
        assert "SUPERSECRETWEBHOOK" not in listed.text

        sent = client.post(f"/api/v1/digests/{did}/send-now")
        assert sent.status_code == 200
        assert len(sent_slack) == 1
        assert "Confirmed Order Value" in sent_slack[0][2]

        # Admin: SMTP digest + MRP PDF + audit logs
        client.post("/api/v1/auth/logout")
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "admin@dusense.local", "password": "AdminPassword!1"},
            ).status_code
            == 200
        )
        mrp_pdf = client.post("/api/v1/exports/mrp", json={"format": "pdf", "max_rows": 20})
        assert mrp_pdf.status_code == 200
        assert mrp_pdf.content[:5] == b"%PDF-"

        email_d = client.post(
            "/api/v1/digests",
            json={
                "name": "MRP Weekly",
                "vertical": "mrp",
                "channel": "email",
                "recipient": "ops@company.local",
            },
        )
        assert email_d.status_code == 201
        assert client.post(f"/api/v1/digests/{email_d.json()['id']}/send-now").status_code == 200
        assert len(sent_smtp) == 1
        assert "Manufacturing Orders" in sent_smtp[0][2]

        logs = client.get("/api/v1/system/audit-logs")
        assert logs.status_code == 200
        actions = {row["action"] for row in logs.json()["logs"]}
        assert "export.sales" in actions
        assert "export.mrp" in actions
        assert "digest.sent" in actions
    finally:
        app.dependency_overrides.clear()
        sa_engine.dispose()
