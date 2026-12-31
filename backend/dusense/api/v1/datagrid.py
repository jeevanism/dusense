"""High-performance server-side DataGrid endpoint backed by DuckDB."""

from __future__ import annotations

import time
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dusense.api.v1.serializers import rows_to_dicts
from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine, QueryPoolBusyError
from dusense.semantic.compiler import compile_sales_datagrid
from dusense.semantic.mrp_compiler import compile_mrp_datagrid, compile_mrp_moves_datagrid

router = APIRouter(prefix="/api/v1/datagrid", tags=["datagrid"])


class SalesDataGridRequest(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    team_id: int | None = None
    order_state: str | None = None
    search: str | None = Field(default=None, max_length=120)
    sort_by: str = "order_date"
    sort_dir: str = "desc"
    limit: int = Field(default=100, ge=1, le=500)
    offset: int = Field(default=0, ge=0)
    snapshot_id: str | None = None


@router.post("/sales")
def query_sales_datagrid(
    payload: SalesDataGridRequest,
    principal: Annotated[Principal, Depends(require_permission("sales:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    cols, data_sql, data_params, count_sql, count_params = compile_sales_datagrid(
        principal=principal,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        team_id=payload.team_id,
        order_state=payload.order_state,
        search=payload.search,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir,
        limit=payload.limit,
        offset=payload.offset,
    )

    t0 = time.perf_counter()
    try:
        snap_id = payload.snapshot_id or engine.resolve_active_snapshot_id()
        if not snap_id:
            raise HTTPException(status_code=404, detail="No active snapshot published yet.")
        _, _, count_rows = engine.execute(
            count_sql,
            count_params,
            snapshot_id=snap_id,
            timeout_seconds=settings.datagrid_timeout_seconds,
        )
        total_rows = int(count_rows[0][0]) if count_rows else 0
        _, out_cols, out_rows = engine.execute(
            data_sql,
            data_params,
            snapshot_id=snap_id,
            timeout_seconds=settings.datagrid_timeout_seconds,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "snapshot_id": snap_id,
        "execution_ms": elapsed_ms,
        "total_rows": total_rows,
        "limit": payload.limit,
        "offset": payload.offset,
        "columns": cols,
        "rows": rows_to_dicts(out_cols, out_rows),
    }


class MrpDataGridRequest(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    state: str | None = None
    only_outdated_bom: bool = False
    search: str | None = Field(default=None, max_length=120)
    sort_by: str = "start_date"
    sort_dir: str = "desc"
    limit: int = Field(default=100, ge=1, le=500)
    offset: int = Field(default=0, ge=0)
    snapshot_id: str | None = None


class MrpMovesDataGridRequest(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    only_scrap: bool = False
    search: str | None = Field(default=None, max_length=120)
    sort_by: str = "move_date"
    sort_dir: str = "desc"
    limit: int = Field(default=100, ge=1, le=500)
    offset: int = Field(default=0, ge=0)
    snapshot_id: str | None = None


@router.post("/mrp")
def query_mrp_datagrid(
    payload: MrpDataGridRequest,
    principal: Annotated[Principal, Depends(require_permission("mrp:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    cols, data_sql, data_params, count_sql, count_params = compile_mrp_datagrid(
        principal=principal,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        state=payload.state,
        only_outdated_bom=payload.only_outdated_bom,
        search=payload.search,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir,
        limit=payload.limit,
        offset=payload.offset,
    )
    t0 = time.perf_counter()
    try:
        snap_id = payload.snapshot_id or engine.resolve_active_snapshot_id()
        if not snap_id:
            raise HTTPException(status_code=404, detail="No active snapshot published yet.")
        total_rows = int(
            engine.execute(
                count_sql,
                count_params,
                snapshot_id=snap_id,
                timeout_seconds=settings.datagrid_timeout_seconds,
            )[2][0][0]
        )
        _, out_cols, out_rows = engine.execute(
            data_sql,
            data_params,
            snapshot_id=snap_id,
            timeout_seconds=settings.datagrid_timeout_seconds,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {
        "snapshot_id": snap_id,
        "execution_ms": round((time.perf_counter() - t0) * 1000, 2),
        "total_rows": total_rows,
        "limit": payload.limit,
        "offset": payload.offset,
        "columns": cols,
        "rows": rows_to_dicts(out_cols, out_rows),
    }


@router.post("/mrp-moves")
def query_mrp_moves_datagrid(
    payload: MrpMovesDataGridRequest,
    principal: Annotated[Principal, Depends(require_permission("mrp:read"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    cols, data_sql, data_params, count_sql, count_params = compile_mrp_moves_datagrid(
        principal=principal,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        only_scrap=payload.only_scrap,
        search=payload.search,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir,
        limit=payload.limit,
        offset=payload.offset,
    )
    t0 = time.perf_counter()
    try:
        snap_id = payload.snapshot_id or engine.resolve_active_snapshot_id()
        if not snap_id:
            raise HTTPException(status_code=404, detail="No active snapshot published yet.")
        total_rows = int(
            engine.execute(
                count_sql,
                count_params,
                snapshot_id=snap_id,
                timeout_seconds=settings.datagrid_timeout_seconds,
            )[2][0][0]
        )
        _, out_cols, out_rows = engine.execute(
            data_sql,
            data_params,
            snapshot_id=snap_id,
            timeout_seconds=settings.datagrid_timeout_seconds,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {
        "snapshot_id": snap_id,
        "execution_ms": round((time.perf_counter() - t0) * 1000, 2),
        "total_rows": total_rows,
        "limit": payload.limit,
        "offset": payload.offset,
        "columns": cols,
        "rows": rows_to_dicts(out_cols, out_rows),
    }
