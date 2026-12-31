"""Controlled read-only PostgreSQL extraction using psycopg v3 + PyArrow."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pyarrow as pa
from psycopg import sql

from dusense.etl.connectors.base import SourceConnector, SourceGuardrails
from dusense.odoo.capabilities import TableSpec

logger = logging.getLogger(__name__)

NUMERIC_OID = 1700
NUMERIC_ARROW_TYPE = pa.decimal128(38, 12)
NUMERIC_QUANT = Decimal("0.000000000001")


def _pg_type_to_arrow(type_code: int | None) -> pa.DataType:
    """Map PostgreSQL OIDs to exact, cross-batch-consistent Arrow types."""
    oid_map: dict[int, pa.DataType] = {
        16: pa.bool_(),
        20: pa.int64(),
        21: pa.int64(),
        23: pa.int64(),
        700: pa.float64(),
        701: pa.float64(),
        1082: pa.date32(),
        1114: pa.timestamp("us"),
        1184: pa.timestamp("us"),
        NUMERIC_OID: NUMERIC_ARROW_TYPE,
    }
    return oid_map.get(type_code or 0, pa.string())


def _normalize_cell(val: Any, target_type: pa.DataType, is_jsonb: bool) -> Any:
    if val is None:
        return None
    if is_jsonb or isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=False)
    if pa.types.is_decimal(target_type):
        if isinstance(val, Decimal):
            return val.quantize(NUMERIC_QUANT, rounding=ROUND_HALF_UP)
        return Decimal(str(val)).quantize(NUMERIC_QUANT, rounding=ROUND_HALF_UP)
    if pa.types.is_timestamp(target_type) and isinstance(val, datetime) and val.tzinfo is not None:
        return val.astimezone(UTC).replace(tzinfo=None)
    if pa.types.is_string(target_type) and not isinstance(val, str):
        return str(val)
    return val


def extract_table_schema_and_batches(
    connector: SourceConnector,
    spec: TableSpec,
    present_columns: set[str],
    guardrails: SourceGuardrails,
    watermark: datetime | None = None,
    last_id: int = 0,
) -> tuple[list[str], pa.Schema, Iterator[pa.RecordBatch]]:
    """Return ordered column names, Arrow schema, and streaming batches (handles 0-row tables)."""
    cols = [c for c in spec.columns if c in present_columns]
    cols.extend(c for c in spec.optional_columns if c in present_columns)
    if not cols:
        raise ValueError(f"No allow-listed columns found for table {spec.name}")

    jsonb_set = set(spec.jsonb_columns)
    select_list = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
    query = sql.SQL("SELECT {cols} FROM {tbl}").format(
        cols=select_list,
        tbl=sql.Identifier("public", spec.name),
    )
    params: list[Any] = []
    if spec.sync_mode == "incremental" and spec.watermark and watermark is not None:
        overlap_start = watermark - timedelta(minutes=guardrails.overlap_minutes)
        query += sql.SQL(" WHERE ({wm}, id) >= (%s, %s) ORDER BY {wm} ASC, id ASC").format(
            wm=sql.Identifier(spec.watermark)
        )
        params = [overlap_start, last_id]
    elif spec.pk == ["id"]:
        query += sql.SQL(" ORDER BY id ASC")

    batches: list[pa.RecordBatch] = []
    cursor_name = f"dusense_{spec.name}"
    with connector.connect() as conn, conn.cursor(name=cursor_name) as cur:
        cur.itersize = guardrails.batch_size
        cur.execute(query, params)
        first_rows = cur.fetchmany(guardrails.batch_size)
        arrow_fields = [
            pa.field(
                col,
                pa.string()
                if col in jsonb_set
                else _pg_type_to_arrow(cur.description[idx].type_code if cur.description else None),
            )
            for idx, col in enumerate(cols)
        ]
        schema = pa.schema(arrow_fields)

        def _rows_to_batch(rows: list[tuple[Any, ...]]) -> pa.RecordBatch:
            col_arrays: dict[str, list[Any]] = {c: [] for c in cols}
            for row in rows:
                for idx, col in enumerate(cols):
                    col_arrays[col].append(
                        _normalize_cell(row[idx], schema.field(idx).type, col in jsonb_set)
                    )
            return pa.RecordBatch.from_pydict(col_arrays, schema=schema)

        if first_rows:
            batches.append(_rows_to_batch(first_rows))
            while True:
                more = cur.fetchmany(guardrails.batch_size)
                if not more:
                    break
                batches.append(_rows_to_batch(more))

    return cols, schema, iter(batches)


def extract_table_batches(
    connector: SourceConnector,
    spec: TableSpec,
    present_columns: set[str],
    guardrails: SourceGuardrails,
    watermark: datetime | None = None,
    last_id: int = 0,
) -> Iterator[pa.RecordBatch]:
    """Convenience wrapper returning RecordBatch iterator."""
    _, _, it = extract_table_schema_and_batches(
        connector, spec, present_columns, guardrails, watermark=watermark, last_id=last_id
    )
    return it


def extract_table_table(
    connector: SourceConnector,
    spec: TableSpec,
    present_columns: set[str],
    guardrails: SourceGuardrails,
    watermark: datetime | None = None,
    last_id: int = 0,
) -> pa.Table:
    """Return a PyArrow Table (properly typed even when 0 rows match)."""
    _, schema, it = extract_table_schema_and_batches(
        connector, spec, present_columns, guardrails, watermark=watermark, last_id=last_id
    )
    batches = list(it)
    if not batches:
        return pa.Table.from_batches([], schema=schema)
    return pa.Table.from_batches(batches, schema=schema)


def extract_table_ids(
    connector: SourceConnector,
    spec: TableSpec,
    guardrails: SourceGuardrails,
) -> set[int]:
    """Fetch primary-key IDs only for hard-delete reconciliation."""
    if spec.pk != ["id"]:
        raise ValueError(f"ID reconciliation requires single 'id' PK (got {spec.pk})")
    query = sql.SQL("SELECT id FROM {tbl}").format(tbl=sql.Identifier("public", spec.name))
    ids: set[int] = set()
    with connector.connect() as conn, conn.cursor(name=f"dusense_ids_{spec.name}") as cur:
        cur.itersize = guardrails.batch_size
        cur.execute(query)
        while True:
            rows = cur.fetchmany(guardrails.batch_size)
            if not rows:
                break
            ids.update(int(r[0]) for r in rows)
    logger.info("Reconciliation fetched %d IDs for %s", len(ids), spec.name)
    return ids
