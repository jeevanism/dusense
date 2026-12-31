"""Scheduled digest management & on-demand delivery endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_current_principal, get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.db.system_db import ScheduledDigest, get_db_session, record_audit
from dusense.notifications.digests import (
    mask_recipient,
    render_digest_summary,
    send_slack_digest,
    send_smtp_digest,
)

router = APIRouter(prefix="/api/v1/digests", tags=["digests"])


class CreateDigestRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    vertical: Literal["sales", "mrp"] = "sales"
    channel: Literal["email", "slack"] = "email"
    recipient: str = Field(min_length=3, max_length=512)
    cron_expr: str = Field(default="0 8 * * 1", min_length=9, max_length=64)
    reporting_currency: str | None = Field(default=None, min_length=3, max_length=3)


@router.get("")
def list_digests(
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    query = select(ScheduledDigest).order_by(desc(ScheduledDigest.created_at))
    if not principal.has_permission("admin:users"):
        query = query.where(or_(ScheduledDigest.user_id == principal.user_id))
    rows = session.scalars(query).all()
    return {
        "digests": [
            {
                "id": d.id,
                "name": d.name,
                "vertical": d.vertical,
                "channel": d.channel,
                "recipient": mask_recipient(d.channel, d.recipient),
                "cron_expr": d.cron_expr,
                "reporting_currency": d.reporting_currency,
                "is_active": d.is_active,
                "last_sent_at": d.last_sent_at.isoformat() if d.last_sent_at else None,
                "last_status": d.last_status,
            }
            for d in rows
        ]
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_digest(
    payload: CreateDigestRequest,
    principal: Annotated[Principal, Depends(require_permission("export:run"))],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    required_vert = "sales:read" if payload.vertical == "sales" else "mrp:read"
    if not principal.has_permission(required_vert):
        raise HTTPException(status_code=403, detail=f"Missing permission: {required_vert}")
    if payload.channel == "slack" and not payload.recipient.startswith("https://"):
        raise HTTPException(status_code=400, detail="Slack webhook URL must start with https://")

    digest = ScheduledDigest(
        user_id=principal.user_id,
        name=payload.name,
        vertical=payload.vertical,
        channel=payload.channel,
        recipient=payload.recipient,
        cron_expr=payload.cron_expr,
        reporting_currency=payload.reporting_currency.upper()
        if payload.reporting_currency
        else None,
        is_active=True,
    )
    session.add(digest)
    session.commit()
    session.refresh(digest)
    record_audit(
        session,
        user_id=principal.user_id,
        action="digest.create",
        resource=str(digest.id),
        details={"vertical": digest.vertical, "channel": digest.channel},
    )
    return {
        "id": digest.id,
        "name": digest.name,
        "vertical": digest.vertical,
        "channel": digest.channel,
        "recipient": mask_recipient(digest.channel, digest.recipient),
        "cron_expr": digest.cron_expr,
    }


@router.post("/{digest_id}/send-now")
def send_digest_now(
    digest_id: int,
    principal: Annotated[Principal, Depends(require_permission("export:run"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    digest = session.get(ScheduledDigest, digest_id)
    if digest is None:
        raise HTTPException(status_code=404, detail="Digest not found.")
    if digest.user_id != principal.user_id and not principal.has_permission("admin:users"):
        raise HTTPException(status_code=403, detail="Not permitted to trigger this digest.")

    try:
        rendered = render_digest_summary(
            vertical=digest.vertical,
            principal=principal,
            engine=engine,
            reporting_currency=digest.reporting_currency,
        )
        if digest.channel == "email":
            send_smtp_digest(settings, digest.recipient, digest.name, rendered["text"])
        else:
            send_slack_digest(digest.recipient, digest.name, rendered["text"])
        digest.last_status = "sent"
    except Exception as exc:
        digest.last_status = "failed"
        digest.last_sent_at = datetime.now(UTC)
        session.commit()
        raise HTTPException(status_code=502, detail=f"Digest delivery failed: {exc}") from exc

    digest.last_sent_at = datetime.now(UTC)
    session.commit()
    record_audit(
        session,
        user_id=principal.user_id,
        action="digest.sent",
        resource=str(digest.id),
        details={"snapshot_id": rendered["snapshot_id"], "channel": digest.channel},
    )
    return {
        "status": "sent",
        "snapshot_id": rendered["snapshot_id"],
        "preview": rendered["text"],
    }


@router.delete("/{digest_id}")
def delete_digest(
    digest_id: int,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, str]:
    digest = session.get(ScheduledDigest, digest_id)
    if digest is None:
        raise HTTPException(status_code=404, detail="Digest not found.")
    if digest.user_id != principal.user_id and not principal.has_permission("admin:users"):
        raise HTTPException(status_code=403, detail="Not permitted to delete this digest.")
    session.delete(digest)
    session.commit()
    return {"status": "deleted"}
