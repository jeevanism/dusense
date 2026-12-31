"""End-to-end Phase 1 Odoo 20 Community -> Bronze Parquet -> marts.duckdb sync runner."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import pyarrow as pa
from sqlalchemy import select
from sqlalchemy.orm import Session

from dusense.core.config import Settings
from dusense.db.system_db import SyncJob, TableSyncState
from dusense.etl.bronze import (
    merge_incremental_bronze,
    reconcile_deletes_bronze,
    write_full_bronze,
)
from dusense.etl.connectors.base import SourceConnector, SourceGuardrails
from dusense.etl.connectors.pg_backup_clone import PgBackupCloneConnector
from dusense.etl.connectors.pg_direct import PgDirectConnector
from dusense.etl.connectors.pg_replica import PgReplicaConnector
from dusense.etl.extractor import extract_table_ids, extract_table_table
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import generate_snapshot_id, publish_snapshot
from dusense.odoo.schema_inspector import load_table_specs

logger = logging.getLogger(__name__)


def build_connector(settings: Settings) -> tuple[SourceConnector, SourceGuardrails]:
    guardrails = SourceGuardrails(
        max_connections=settings.source_max_connections,
        batch_size=settings.source_batch_size,
        statement_timeout_s=settings.source_statement_timeout_s,
        lock_timeout_s=settings.source_lock_timeout_s,
        max_window_min=settings.source_max_window_min,
        overlap_minutes=settings.sync_overlap_minutes,
    )
    if settings.source_profile == "pg_replica":
        return PgReplicaConnector(settings.source_dsn, guardrails), guardrails
    if settings.source_profile == "pg_backup_clone":
        return PgBackupCloneConnector(settings.source_dsn, guardrails), guardrails
    return PgDirectConnector(settings.source_dsn, guardrails), guardrails


def _inspect_present_columns(connector: SourceConnector) -> dict[str, set[str]]:
    present: dict[str, set[str]] = {}
    with connector.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name, column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
            """
        )
        for tname, cname in cur.fetchall():
            present.setdefault(tname, set()).add(cname)
    return present


def _compute_new_watermark(table: pa.Table, wm_col: str | None) -> tuple[datetime | None, int]:
    if table.num_rows == 0:
        return None, 0
    max_wm: datetime | None = None
    max_id = 0
    if "id" in table.column_names:
        ids = [int(v) for v in table.column("id").to_pylist() if v is not None]
        if ids:
            max_id = max(ids)
    if wm_col and wm_col in table.column_names:
        wms = [v for v in table.column(wm_col).to_pylist() if v is not None]
        if wms:
            raw_max = max(wms)
            if isinstance(raw_max, datetime):
                max_wm = raw_max if raw_max.tzinfo else raw_max.replace(tzinfo=UTC)
    return max_wm, max_id


def run_sync(
    settings: Settings,
    session: Session | None = None,
    full_refresh: bool = False,
    reconcile_deletes: bool = False,
) -> dict[str, Any]:
    """Run controlled read-only Odoo 20 Community sync -> Bronze -> marts.duckdb -> publish.

    Guarantees:
    - Rejects incompatible schemas / legacy pre-Odoo-20 tables before extracting.
    - Advances `table_sync_state` watermarks ONLY AFTER atomic snapshot publish succeeds.
    - Leaves the previously active snapshot completely untouched on any failure.
    """
    if not settings.source_host:
        raise ValueError("DUSENSE_SOURCE_HOST is not configured.")

    connector, guardrails = build_connector(settings)
    job: SyncJob | None = None
    if session is not None:
        job = SyncJob(
            source_name=settings.source_name,
            profile=connector.profile,
            status="inspecting",
            started_at=datetime.now(UTC),
        )
        session.add(job)
        session.commit()
        session.refresh(job)

    pending_watermarks: dict[str, tuple[datetime | None, int, int]] = {}
    total_extracted = 0

    try:
        # 1. Verify Odoo 20 Community compatibility first
        report = connector.inspect()
        if not report.compatible:
            raise RuntimeError(
                f"Source DB failed Odoo 20 Community compatibility check: {report.notes}"
            )
        if job and session:
            job.status = "extracting"
            session.commit()

        present_map = _inspect_present_columns(connector)
        specs = load_table_specs()

        # 2. Extract allow-listed tables into Bronze ZSTD Parquet
        for tname, spec in specs.items():
            if tname not in present_map:
                logger.info("Skipping absent optional table %s", tname)
                continue

            existing_state: TableSyncState | None = None
            if session is not None and not full_refresh:
                existing_state = session.scalar(
                    select(TableSyncState).where(
                        TableSyncState.source_name == settings.source_name,
                        TableSyncState.table_name == tname,
                    )
                )

            wm = (
                existing_state.last_watermark
                if existing_state and not full_refresh and spec.sync_mode == "incremental"
                else None
            )
            last_id = existing_state.last_id if existing_state and wm is not None else 0

            arrow_tbl = extract_table_table(
                connector=connector,
                spec=spec,
                present_columns=present_map[tname],
                guardrails=guardrails,
                watermark=wm,
                last_id=last_id,
            )
            total_extracted += arrow_tbl.num_rows

            if spec.sync_mode == "full" or full_refresh or wm is None:
                row_total = write_full_bronze(
                    settings.bronze_dir,
                    tname,
                    arrow_tbl,
                    sort_cols=spec.pk,
                )
            else:
                row_total = merge_incremental_bronze(
                    settings.bronze_dir,
                    tname,
                    arrow_tbl,
                    pk=spec.pk[0],
                    watermark_col=spec.watermark or "write_date",
                    partition_col=spec.partition_col,
                )
                if reconcile_deletes and spec.pk == ["id"]:
                    live_ids = extract_table_ids(connector, spec, guardrails)
                    removed = reconcile_deletes_bronze(
                        settings.bronze_dir,
                        tname,
                        live_ids,
                        pk="id",
                        partition_col=spec.partition_col,
                    )
                    row_total = max(0, row_total - removed)

            new_wm, new_id = _compute_new_watermark(arrow_tbl, spec.watermark)
            pending_watermarks[tname] = (
                new_wm or (existing_state.last_watermark if existing_state else None),
                new_id or (existing_state.last_id if existing_state else 0),
                row_total,
            )
            logger.info(
                "Synced Bronze %s: extracted=%d, total=%d, mode=%s",
                tname,
                arrow_tbl.num_rows,
                row_total,
                "full"
                if (spec.sync_mode == "full" or full_refresh or wm is None)
                else "incremental",
            )

        # 3. Build self-contained marts.duckdb in staging & validate
        if job and session:
            job.status = "building_marts"
            session.commit()

        snap_id = generate_snapshot_id()
        staging_dir = settings.staging_dir / snap_id
        row_counts = build_marts_duckdb(
            bronze_dir=settings.bronze_dir,
            output_duckdb_path=staging_dir / "marts.duckdb",
            preferred_lang=settings.preferred_lang,
            temp_dir=settings.temp_dir,
        )

        # 4. Atomic publish (active.json swap + ref-count GC)
        manifest = publish_snapshot(
            source_root=settings.source_root,
            staging_snapshot_dir=staging_dir,
            snapshot_id=snap_id,
            row_counts=row_counts,
            source_profile=connector.profile,
            retention=settings.snapshot_retention,
        )

        # 5. Deferred watermark commit — ONLY AFTER atomic publish succeeds!
        if session is not None:
            for tname, (wm_val, id_val, r_total) in pending_watermarks.items():
                st = session.scalar(
                    select(TableSyncState).where(
                        TableSyncState.source_name == settings.source_name,
                        TableSyncState.table_name == tname,
                    )
                )
                if st is None:
                    st = TableSyncState(source_name=settings.source_name, table_name=tname)
                    session.add(st)
                st.last_watermark = wm_val
                st.last_id = id_val
                st.row_count = r_total
                st.status = "ok"

            if job:
                job.status = "published"
                job.snapshot_id = snap_id
                job.rows_processed = total_extracted
                job.finished_at = datetime.now(UTC)
            session.commit()

        return {
            "status": "published",
            "profile": connector.profile,
            "rows_extracted": total_extracted,
            "snapshot": manifest,
        }
    except Exception as exc:
        if job and session:
            job.status = "failed"
            job.error_message = str(exc)
            job.finished_at = datetime.now(UTC)
            session.commit()
        raise
