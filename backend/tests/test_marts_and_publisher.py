"""End-to-end test: synthetic -> marts.duckdb -> sandbox -> atomic publish -> lease GC."""

from pathlib import Path

from dusense.core.config import Settings
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import (
    gc_old_snapshots,
    list_snapshots,
    publish_snapshot,
    rollback_snapshot,
    snapshot_lease,
)
from dusense.etl.synthetic import generate_synthetic_bronze


def test_end_to_end_pipeline_and_lease_gc(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", source_name="test-odoo", snapshot_retention=1)
    generate_synthetic_bronze(settings.bronze_dir, sales_lines=2_000, mrp_orders=200)

    def _build_and_publish(snap_id: str) -> dict:
        staging = settings.staging_dir / snap_id
        counts = build_marts_duckdb(
            bronze_dir=settings.bronze_dir,
            output_duckdb_path=staging / "marts.duckdb",
            temp_dir=settings.temp_dir,
        )
        return publish_snapshot(
            source_root=settings.source_root,
            staging_snapshot_dir=staging,
            snapshot_id=snap_id,
            row_counts=counts,
            source_profile="synthetic",
            retention=1,
        )

    _build_and_publish("snap-001")

    # Hold a reader lease on snap-001 while snap-002 publishes -> snap-001 MUST NOT be GC'd
    with snapshot_lease(settings.source_root, "snap-001"):
        _build_and_publish("snap-002")
        assert "snap-001" in list_snapshots(settings.source_root)
        assert "snap-002" in list_snapshots(settings.source_root)

    # Once lease is released, GC removes snap-001
    deleted = gc_old_snapshots(settings.source_root, retention=1)
    assert deleted == ["snap-001"]
    assert list_snapshots(settings.source_root) == ["snap-002"]

    # Query engine works with read_only=True AND enable_external_access=false
    engine = DuckDBQueryEngine(settings)
    snap_id, cols, rows = engine.execute("SELECT factor_to_root FROM dim_uom WHERE uom_id = 4")
    assert snap_id == "snap-002"
    assert cols == ["factor_to_root"]
    # Pallet -> Dozen (4x) -> Units (12x) = 48
    assert float(rows[0][0]) == 48.0

    # Verify non-product nullable sales lines are preserved via LEFT JOIN
    _, _, lp_rows = engine.execute(
        "SELECT COUNT(*) FROM fact_sales_order_line WHERE line_kind = 'line_note'"
    )
    assert lp_rows[0][0] > 0

    # Verify product_category path reconstructed from parent_path + jsonb name
    _, _, cat_rows = engine.execute(
        "SELECT category_path FROM dim_product_category WHERE categ_id = 5"
    )
    assert cat_rows[0][0] == "All / Industrial Components / Spare Parts"

    # Verify scrap tracked on stock_move.is_scrap with reason tags
    _, _, scrap_rows = engine.execute(
        "SELECT COUNT(*), COUNT(scrap_reasons) FROM fact_mrp_component_move WHERE is_scrap = true"
    )
    assert scrap_rows[0][0] > 0
    assert scrap_rows[0][1] > 0

    # Publish snap-003 with retention=2 and verify rollback
    _build_and_publish("snap-003")
    staging4 = settings.staging_dir / "snap-004"
    c4 = build_marts_duckdb(settings.bronze_dir, staging4 / "marts.duckdb")
    publish_snapshot(settings.source_root, staging4, "snap-004", c4, retention=2)
    rollback_snapshot(settings.source_root, "snap-003")
    assert engine.resolve_active_snapshot_id() == "snap-003"
