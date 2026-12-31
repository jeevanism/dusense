"""Bronze ZSTD Parquet storage with composite dedup, partition-move cleanup & delete sync."""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq


def _table_dir(bronze_dir: Path, table_name: str) -> Path:
    return bronze_dir / table_name


def _write_atomic_parquet(table: pa.Table, target: Path, compression: str = "zstd") -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(f".{uuid.uuid4().hex}.tmp")
    pq.write_table(table, tmp, compression=compression)
    os.replace(tmp, target)


def write_full_bronze(
    bronze_dir: Path,
    table_name: str,
    table: pa.Table,
    sort_cols: list[str] | None = None,
) -> int:
    """Atomically overwrite a full Bronze table as a single ZSTD Parquet file."""
    tdir = _table_dir(bronze_dir, table_name)
    staging = bronze_dir / f".staging_{table_name}_{uuid.uuid4().hex}"
    staging.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(":memory:")
    try:
        con.register("incoming", table)
        order_clause = ""
        if sort_cols:
            valid = [c for c in sort_cols if c in table.column_names]
            if valid:
                order_clause = " ORDER BY " + ", ".join(f'"{c}"' for c in valid)
        out_file = staging / "part-0.parquet"
        con.execute(
            f"COPY (SELECT * FROM incoming{order_clause}) "
            f"TO '{out_file.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
    finally:
        con.close()

    backup = bronze_dir / f".old_{table_name}_{uuid.uuid4().hex}"
    if tdir.exists():
        os.replace(tdir, backup)
    os.replace(staging, tdir)
    if backup.exists():
        shutil.rmtree(backup)
    return table.num_rows


def merge_incremental_bronze(
    bronze_dir: Path,
    table_name: str,
    incoming: pa.Table,
    pk: str = "id",
    watermark_col: str = "write_date",
    partition_col: str | None = None,
) -> int:
    """Merge incremental rows into Bronze Parquet safely.

    Guarantees:
    1. Deduplicates by (pk) keeping the latest (watermark_col, pk).
    2. Partition-move cleanup: removes old versions of updated pk values from
       ALL existing partitions before publishing updated rows (prevents duplicate
       revenue/counts when a date column moves across year/month boundaries).
    """
    tdir = _table_dir(bronze_dir, table_name)
    existing_files = sorted(tdir.rglob("*.parquet")) if tdir.exists() else []
    if not existing_files and incoming.num_rows == 0:
        return 0

    staging = bronze_dir / f".merge_{table_name}_{uuid.uuid4().hex}"
    staging.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    try:
        con.register("incoming", incoming)
        if existing_files:
            glob_expr = (tdir / "**" / "*.parquet").as_posix()
            # Keep existing rows whose PK is NOT being replaced by incoming batch,
            # union with deduplicated incoming batch (handles partition moves cleanly!).
            con.execute(
                f"""
                CREATE TABLE merged AS
                WITH incoming_dedup AS (
                    SELECT * EXCLUDE (_rn)
                    FROM (
                        SELECT *,
                               ROW_NUMBER() OVER (
                                   PARTITION BY "{pk}"
                                   ORDER BY "{watermark_col}" DESC NULLS LAST, "{pk}" DESC
                               ) AS _rn
                        FROM incoming
                    )
                    WHERE _rn = 1
                ),
                existing_kept AS (
                    SELECT e.*
                    FROM read_parquet('{glob_expr}', hive_partitioning=true, union_by_name=true) e
                    LEFT JOIN (SELECT "{pk}" AS _inc_id FROM incoming_dedup) i
                        ON e."{pk}" = i._inc_id
                    WHERE i._inc_id IS NULL
                )
                SELECT * FROM existing_kept
                UNION ALL BY NAME
                SELECT * FROM incoming_dedup
                """
            )
            # Drop hive partition helper cols if DuckDB injected them
            drop_helpers = [
                c
                for c in [r[0] for r in con.execute("DESCRIBE merged").fetchall()]
                if c in {"_dusense_yr", "_dusense_mo"}
            ]
            for h in drop_helpers:
                con.execute(f'ALTER TABLE merged DROP COLUMN "{h}"')
        else:
            con.execute(
                f"""
                CREATE TABLE merged AS
                SELECT * EXCLUDE (_rn)
                FROM (
                    SELECT *,
                           ROW_NUMBER() OVER (
                               PARTITION BY "{pk}"
                               ORDER BY "{watermark_col}" DESC NULLS LAST, "{pk}" DESC
                           ) AS _rn
                    FROM incoming
                )
                WHERE _rn = 1
                """
            )

        total_rows = int(con.execute("SELECT COUNT(*) FROM merged").fetchone()[0])  # type: ignore[index]
        cols = [r[0] for r in con.execute("DESCRIBE merged").fetchall()]
        if partition_col and partition_col in cols:
            con.execute(
                f"""
                COPY (
                    SELECT *,
                           COALESCE(CAST(EXTRACT(YEAR FROM "{partition_col}") AS VARCHAR), 'unknown') AS _dusense_yr,
                           COALESCE(LPAD(CAST(EXTRACT(MONTH FROM "{partition_col}") AS VARCHAR), 2, '0'), '00') AS _dusense_mo
                    FROM merged
                    ORDER BY "{partition_col}", "{pk}"
                )
                TO '{staging.as_posix()}'
                (FORMAT PARQUET, COMPRESSION ZSTD, PARTITION_BY (_dusense_yr, _dusense_mo))
                """
            )
        else:
            out_file = staging / "part-0.parquet"
            con.execute(
                f'COPY (SELECT * FROM merged ORDER BY "{pk}") '
                f"TO '{out_file.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)"
            )
    finally:
        con.close()

    backup = bronze_dir / f".old_{table_name}_{uuid.uuid4().hex}"
    if tdir.exists():
        os.replace(tdir, backup)
    os.replace(staging, tdir)
    if backup.exists():
        shutil.rmtree(backup)
    return total_rows


def reconcile_deletes_bronze(
    bronze_dir: Path,
    table_name: str,
    live_ids: set[int],
    pk: str = "id",
    partition_col: str | None = None,
) -> int:
    """Remove hard-deleted rows absent from live_ids. Returns count of removed rows."""
    tdir = _table_dir(bronze_dir, table_name)
    if not tdir.exists():
        return 0
    existing_files = sorted(tdir.rglob("*.parquet"))
    if not existing_files:
        return 0

    glob_expr = (tdir / "**" / "*.parquet").as_posix()
    staging = bronze_dir / f".reconcile_{table_name}_{uuid.uuid4().hex}"
    staging.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(":memory:")
    try:
        id_table = pa.table({"_live_id": pa.array(list(live_ids), type=pa.int64())})
        con.register("live_ids", id_table)
        before = int(
            con.execute(
                f"SELECT COUNT(*) FROM read_parquet('{glob_expr}', hive_partitioning=true, union_by_name=true)"
            ).fetchone()[0]  # type: ignore[index]
        )
        con.execute(
            f"""
            CREATE TABLE kept AS
            SELECT e.*
            FROM read_parquet('{glob_expr}', hive_partitioning=true, union_by_name=true) e
            INNER JOIN live_ids l ON e."{pk}" = l._live_id
            """
        )
        cols = [r[0] for r in con.execute("DESCRIBE kept").fetchall()]
        for h in ("_dusense_yr", "_dusense_mo"):
            if h in cols:
                con.execute(f'ALTER TABLE kept DROP COLUMN "{h}"')
                cols.remove(h)
        after = int(con.execute("SELECT COUNT(*) FROM kept").fetchone()[0])  # type: ignore[index]
        if after == before:
            shutil.rmtree(staging)
            return 0
        if partition_col and partition_col in cols:
            con.execute(
                f"""
                COPY (
                    SELECT *,
                           COALESCE(CAST(EXTRACT(YEAR FROM "{partition_col}") AS VARCHAR), 'unknown') AS _dusense_yr,
                           COALESCE(LPAD(CAST(EXTRACT(MONTH FROM "{partition_col}") AS VARCHAR), 2, '0'), '00') AS _dusense_mo
                    FROM kept
                )
                TO '{staging.as_posix()}'
                (FORMAT PARQUET, COMPRESSION ZSTD, PARTITION_BY (_dusense_yr, _dusense_mo))
                """
            )
        else:
            con.execute(
                f"COPY kept TO '{(staging / 'part-0.parquet').as_posix()}' "
                "(FORMAT PARQUET, COMPRESSION ZSTD)"
            )
    finally:
        con.close()

    backup = bronze_dir / f".old_{table_name}_{uuid.uuid4().hex}"
    os.replace(tdir, backup)
    os.replace(staging, tdir)
    shutil.rmtree(backup)
    return before - after
