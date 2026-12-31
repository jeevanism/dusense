"""Governed CSV, Parquet, Excel (.xlsx) & PDF export endpoints (same RLS + snapshot pinning)."""

from __future__ import annotations

import csv
import io
from datetime import date
from typing import Annotated, Any, Literal

import pyarrow as pa
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from dusense.api.v1.serializers import json_safe
from dusense.core.config import Settings, get_settings
from dusense.core.deps import get_query_engine, require_permission
from dusense.core.security import Principal
from dusense.db.duckdb_engine import DuckDBQueryEngine, QueryPoolBusyError
from dusense.db.system_db import get_db_session, record_audit
from dusense.exports.writers import build_pdf_bytes, build_xlsx_bytes
from dusense.semantic.compiler import compile_sales_datagrid
from dusense.semantic.mrp_compiler import compile_mrp_datagrid

router = APIRouter(prefix="/api/v1/exports", tags=["exports"])
ExportFormat = Literal["csv", "parquet", "xlsx", "pdf"]


class SalesExportRequest(BaseModel):
    format: ExportFormat = "csv"
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    team_id: int | None = None
    order_state: str | None = None
    search: str | None = Field(default=None, max_length=120)
    sort_by: str = "order_date"
    sort_dir: str = "desc"
    max_rows: int = Field(default=50_000, ge=1, le=200_000)
    snapshot_id: str | None = None


class MrpExportRequest(BaseModel):
    format: ExportFormat = "csv"
    date_from: date | None = None
    date_to: date | None = None
    company_id: int | None = None
    state: str | None = None
    only_outdated_bom: bool = False
    search: str | None = Field(default=None, max_length=120)
    sort_by: str = "start_date"
    sort_dir: str = "desc"
    max_rows: int = Field(default=50_000, ge=1, le=200_000)
    snapshot_id: str | None = None


def _render_export_response(
    prefix: str,
    title: str,
    fmt: ExportFormat,
    snap_id: str,
    out_cols: list[str],
    rows: list[tuple[Any, ...]],
) -> Response:
    headers = {
        "X-DuSense-Snapshot-Id": snap_id,
        "X-DuSense-Row-Count": str(len(rows)),
    }
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(out_cols)
        for row in rows:
            writer.writerow([json_safe(v) for v in row])
        headers["Content-Disposition"] = f'attachment; filename="{prefix}-{snap_id}.csv"'
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers=headers,
        )
    if fmt == "parquet":
        col_data = {
            col: [json_safe(rows[r][c_idx]) for r in range(len(rows))]
            for c_idx, col in enumerate(out_cols)
        }
        out = io.BytesIO()
        pq.write_table(pa.Table.from_pydict(col_data), out, compression="zstd")
        headers["Content-Disposition"] = f'attachment; filename="{prefix}-{snap_id}.parquet"'
        return Response(
            content=out.getvalue(),
            media_type="application/octet-stream",
            headers=headers,
        )
    if fmt == "xlsx":
        content = build_xlsx_bytes(title, snap_id, out_cols, rows)
        headers["Content-Disposition"] = f'attachment; filename="{prefix}-{snap_id}.xlsx"'
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers=headers,
        )
    content = build_pdf_bytes(title, snap_id, out_cols, rows)
    headers["Content-Disposition"] = f'attachment; filename="{prefix}-{snap_id}.pdf"'
    return Response(content=content, media_type="application/pdf", headers=headers)


@router.post("/sales")
def export_sales(
    payload: SalesExportRequest,
    principal: Annotated[Principal, Depends(require_permission("export:run"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> Response:
    if not principal.has_permission("sales:read"):
        raise HTTPException(status_code=403, detail="Missing required permission: sales:read")

    cols, data_sql, data_params, _, _ = compile_sales_datagrid(
        principal=principal,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        team_id=payload.team_id,
        order_state=payload.order_state,
        search=payload.search,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir,
        limit=payload.max_rows,
        offset=0,
        include_pagination=True,
    )
    try:
        snap_id, out_cols, rows = engine.execute(
            data_sql,
            data_params,
            snapshot_id=payload.snapshot_id,
            timeout_seconds=max(settings.datagrid_timeout_seconds, 60),
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    record_audit(
        session,
        user_id=principal.user_id,
        action="export.sales",
        resource=snap_id,
        details={"format": payload.format, "row_count": len(rows), "columns": len(cols)},
    )
    return _render_export_response(
        "dusense-sales", "Sales Order Lines", payload.format, snap_id, out_cols, rows
    )


@router.post("/mrp")
def export_mrp(
    payload: MrpExportRequest,
    principal: Annotated[Principal, Depends(require_permission("export:run"))],
    engine: Annotated[DuckDBQueryEngine, Depends(get_query_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> Response:
    if not principal.has_permission("mrp:read"):
        raise HTTPException(status_code=403, detail="Missing required permission: mrp:read")

    cols, data_sql, data_params, _, _ = compile_mrp_datagrid(
        principal=principal,
        date_from=payload.date_from,
        date_to=payload.date_to,
        company_id=payload.company_id,
        state=payload.state,
        only_outdated_bom=payload.only_outdated_bom,
        search=payload.search,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir,
        limit=payload.max_rows,
        offset=0,
        include_pagination=True,
    )
    try:
        snap_id, out_cols, rows = engine.execute(
            data_sql,
            data_params,
            snapshot_id=payload.snapshot_id,
            timeout_seconds=max(settings.datagrid_timeout_seconds, 60),
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QueryPoolBusyError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    record_audit(
        session,
        user_id=principal.user_id,
        action="export.mrp",
        resource=snap_id,
        details={"format": payload.format, "row_count": len(rows), "columns": len(cols)},
    )
    return _render_export_response(
        "dusense-mrp", "Manufacturing Orders", payload.format, snap_id, out_cols, rows
    )
