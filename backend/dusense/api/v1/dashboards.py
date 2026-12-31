"""Saved declarative widgets / dashboards (re-executed through each viewer's OWN RLS)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from dusense.ai.orchestrator import execute_widget_spec
from dusense.ai.schemas import WidgetQuerySpec
from dusense.core.deps import get_current_principal, get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine, QueryPoolBusyError
from dusense.db.system_db import SavedWidget, get_db_session, record_audit
from dusense.semantic.validator import (
    SemanticPermissionError,
    SemanticQuerySpec,
    SemanticValidationError,
    validate_query_spec,
)

router = APIRouter(prefix="/api/v1/dashboards", tags=["dashboards"])


class SaveWidgetRequest(BaseModel):
    spec: WidgetQuerySpec
    is_shared: bool = Field(default=False)


@router.get("/widgets")
def list_widgets(
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    rows = session.scalars(
        select(SavedWidget)
        .where(or_(SavedWidget.user_id == principal.user_id, SavedWidget.is_shared.is_(True)))
        .order_by(desc(SavedWidget.created_at))
    ).all()
    return {
        "widgets": [
            {
                "id": w.id,
                "owner_user_id": w.user_id,
                "is_owner": w.user_id == principal.user_id,
                "title": w.title,
                "chart_type": w.chart_type,
                "spec": w.spec_json,
                "is_shared": w.is_shared,
                "created_at": w.created_at.isoformat(),
            }
            for w in rows
        ]
    }


@router.post("/widgets", status_code=status.HTTP_201_CREATED)
def create_widget(
    payload: SaveWidgetRequest,
    principal: Annotated[Principal, Depends(require_permission("dashboard:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    spec = payload.spec
    try:
        validate_query_spec(
            SemanticQuerySpec(
                model=spec.model,
                metrics=spec.metrics,
                dimensions=spec.dimensions,
                date_from=spec.date_from,
                date_to=spec.date_to,
                company_id=spec.company_id,
                team_id=spec.team_id,
                order_state=spec.state,
                reporting_currency=spec.reporting_currency,
                limit=spec.limit,
            ),
            principal,
        )
    except SemanticPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SemanticValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    widget = SavedWidget(
        user_id=principal.user_id,
        title=spec.title,
        chart_type=spec.chart_type,
        spec_json=spec.model_dump(mode="json"),
        is_shared=payload.is_shared,
    )
    session.add(widget)
    session.commit()
    session.refresh(widget)
    record_audit(
        session,
        user_id=principal.user_id,
        action="dashboard.pin_widget",
        resource=str(widget.id),
        details={"title": widget.title, "model": spec.model, "shared": payload.is_shared},
    )
    return {
        "id": widget.id,
        "title": widget.title,
        "chart_type": widget.chart_type,
        "spec": widget.spec_json,
        "is_shared": widget.is_shared,
    }


@router.post("/widgets/{widget_id}/run")
def run_widget(
    widget_id: int,
    principal: Annotated[Principal, Depends(get_current_principal)],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    session: Annotated[Session, Depends(get_db_session)],
    reporting_currency: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    widget = session.get(SavedWidget, widget_id)
    if widget is None or (widget.user_id != principal.user_id and not widget.is_shared):
        raise HTTPException(status_code=404, detail="Widget not found.")
    spec = WidgetQuerySpec.model_validate(widget.spec_json)
    try:
        result = execute_widget_spec(
            spec, principal, engine, reporting_currency_override=reporting_currency
        )
    except SemanticPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SemanticValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    return {"id": widget.id, "title": widget.title, "spec": widget.spec_json, **result}


@router.delete("/widgets/{widget_id}")
def delete_widget(
    widget_id: int,
    principal: Annotated[Principal, Depends(get_current_principal)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, str]:
    widget = session.get(SavedWidget, widget_id)
    if widget is None:
        raise HTTPException(status_code=404, detail="Widget not found.")
    if widget.user_id != principal.user_id and not principal.has_permission("admin:users"):
        raise HTTPException(status_code=403, detail="Not permitted to delete this widget.")
    session.delete(widget)
    session.commit()
    return {"status": "deleted"}
