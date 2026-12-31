"""System status, snapshot manifest, semantic catalog, compatibility & rollback endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_current_principal, require_permission
from dusense.core.security import Principal
from dusense.db.system_db import AuditLog, SyncJob, get_db_session, record_audit
from dusense.etl.publisher import (
    get_active_snapshot_manifest,
    list_snapshots,
    rollback_snapshot,
)
from dusense.etl.sync import run_sync
from dusense.odoo.schema_inspector import inspect_pg_dump
from dusense.semantic.validator import list_permitted_catalog

router = APIRouter(prefix="/api/v1/system", tags=["system"])


@router.get("/snapshot")
def system_snapshot(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    manifest = get_active_snapshot_manifest(settings.source_root)
    if not manifest:
        raise HTTPException(
            status_code=404,
            detail="No published snapshot yet. Run `uv run python -m dusense.worker synthetic`.",
        )
    return {
        "active": manifest,
        "retained_snapshots": list_snapshots(settings.source_root),
    }


@router.get("/semantic-catalog")
def semantic_catalog(
    principal: Annotated[Principal, Depends(get_current_principal)],
    model: Annotated[str, Query()] = "sales_order_lines",
) -> dict[str, object]:
    if model == "all":
        return {
            "models": [
                list_permitted_catalog(principal, "sales_order_lines"),
                list_permitted_catalog(principal, "mrp_production"),
            ]
        }
    return list_permitted_catalog(principal, model)


@router.get("/sync-status")
def sync_status(
    _: Annotated[Principal, Depends(get_current_principal)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    manifest = get_active_snapshot_manifest(settings.source_root)
    jobs = session.scalars(select(SyncJob).order_by(desc(SyncJob.started_at)).limit(20)).all()
    return {
        "source_name": settings.source_name,
        "source_profile": settings.source_profile,
        "schedule_cron": settings.sync_schedule_cron,
        "guardrails": {
            "max_connections": settings.source_max_connections,
            "batch_size": settings.source_batch_size,
            "statement_timeout_s": settings.source_statement_timeout_s,
            "lock_timeout_s": settings.source_lock_timeout_s,
            "dashboard_access_to_odoo": "disabled",
        },
        "active_snapshot": manifest,
        "retained_snapshots": list_snapshots(settings.source_root),
        "recent_jobs": [
            {
                "id": j.id,
                "profile": j.profile,
                "status": j.status,
                "snapshot_id": j.snapshot_id,
                "rows_processed": j.rows_processed,
                "error_message": j.error_message,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in jobs
        ],
    }


@router.get("/compatibility")
def compatibility_check(
    _: Annotated[Principal, Depends(require_permission("admin:sync"))],
) -> dict[str, object]:
    repo_dump = Path(__file__).resolve().parents[4] / "odoo-20" / "odoo_schema.sql"
    if not repo_dump.exists():
        return {
            "status": "no_reference_dump",
            "message": "Run `uv run python -m dusense.worker inspect-dump <path>` or connect a live Odoo 20 Community DB.",
        }
    return inspect_pg_dump(repo_dump).to_dict()


@router.get("/audit-logs")
def audit_logs(
    _: Annotated[Principal, Depends(require_permission("admin:users"))],
    session: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, object]:
    rows = session.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)).all()
    return {
        "logs": [
            {
                "id": a.id,
                "user_id": a.user_id,
                "action": a.action,
                "resource": a.resource,
                "details": a.details,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ]
    }


@router.post("/sync-now")
def trigger_sync_now(
    principal: Annotated[Principal, Depends(require_permission("admin:sync"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
    full_refresh: Annotated[bool, Query()] = False,
) -> dict[str, object]:
    """Run controlled read-only Odoo 20 sync on demand (admin:sync only)."""
    try:
        result = run_sync(settings=settings, session=session, full_refresh=full_refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sync failed: {exc}") from exc
    record_audit(
        session,
        user_id=principal.user_id,
        action="system.sync",
        resource=str(result["snapshot"]["snapshot_id"]),
        details={"profile": result["profile"], "rows_extracted": result["rows_extracted"]},
    )
    return result


@router.post("/rollback/{snapshot_id}")
def trigger_rollback(
    snapshot_id: str,
    principal: Annotated[Principal, Depends(require_permission("admin:sync"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    try:
        manifest = rollback_snapshot(settings.source_root, snapshot_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    record_audit(
        session,
        user_id=principal.user_id,
        action="system.rollback",
        resource=snapshot_id,
    )
    return {"status": "rolled_back", "active": manifest}
