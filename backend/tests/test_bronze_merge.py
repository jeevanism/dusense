"""Tests for Bronze Parquet merge: dedup, partition-move cleanup & delete reconciliation."""

from datetime import datetime
from pathlib import Path

import duckdb
import pyarrow as pa

from dusense.etl.bronze import merge_incremental_bronze, reconcile_deletes_bronze


def test_partition_move_and_dedup(tmp_path: Path) -> None:
    bronze_dir = tmp_path / "bronze"

    initial = pa.table(
        {
            "id": pa.array([1, 2], type=pa.int64()),
            "order_date": pa.array(
                [datetime(2026, 1, 10), datetime(2026, 1, 20)],
                type=pa.timestamp("us"),
            ),
            "amount": pa.array([100.0, 200.0], type=pa.float64()),
            "write_date": pa.array(
                [datetime(2026, 1, 10, 9), datetime(2026, 1, 20, 9)],
                type=pa.timestamp("us"),
            ),
        }
    )
    rows = merge_incremental_bronze(bronze_dir, "sale_order", initial, partition_col="order_date")
    assert rows == 2

    # Order 1 moves from January -> February AND batch contains a duplicate older version of Order 1
    update = pa.table(
        {
            "id": pa.array([1, 1, 3], type=pa.int64()),
            "order_date": pa.array(
                [datetime(2026, 1, 10), datetime(2026, 2, 5), datetime(2026, 2, 12)],
                type=pa.timestamp("us"),
            ),
            "amount": pa.array([100.0, 150.0, 300.0], type=pa.float64()),
            "write_date": pa.array(
                [datetime(2026, 1, 10, 9), datetime(2026, 2, 5, 12), datetime(2026, 2, 12, 8)],
                type=pa.timestamp("us"),
            ),
        }
    )
    rows = merge_incremental_bronze(bronze_dir, "sale_order", update, partition_col="order_date")
    assert rows == 3

    con = duckdb.connect(":memory:")
    result = con.execute(
        f"""
        SELECT id, CAST(order_date AS DATE), amount
        FROM read_parquet('{(bronze_dir / "sale_order" / "**" / "*.parquet").as_posix()}',
                          hive_partitioning=true)
        ORDER BY id
        """
    ).fetchall()
    con.close()
    assert len(result) == 3
    assert result[0][0] == 1 and str(result[0][1]) == "2026-02-05" and result[0][2] == 150.0


def test_reconcile_hard_deletes(tmp_path: Path) -> None:
    bronze_dir = tmp_path / "bronze"
    tbl = pa.table(
        {
            "id": pa.array([10, 20, 30], type=pa.int64()),
            "order_date": pa.array(
                [datetime(2026, 3, 1), datetime(2026, 3, 2), datetime(2026, 4, 1)],
                type=pa.timestamp("us"),
            ),
            "write_date": pa.array(
                [datetime(2026, 3, 1), datetime(2026, 3, 2), datetime(2026, 4, 1)],
                type=pa.timestamp("us"),
            ),
        }
    )
    merge_incremental_bronze(bronze_dir, "sale_order", tbl, partition_col="order_date")
    removed = reconcile_deletes_bronze(
        bronze_dir, "sale_order", live_ids={10, 30}, partition_col="order_date"
    )
    assert removed == 1

    con = duckdb.connect(":memory:")
    ids = [
        r[0]
        for r in con.execute(
            f"SELECT id FROM read_parquet('{(bronze_dir / 'sale_order' / '**' / '*.parquet').as_posix()}', "
            "hive_partitioning=true) ORDER BY id"
        ).fetchall()
    ]
    con.close()
    assert ids == [10, 30]
