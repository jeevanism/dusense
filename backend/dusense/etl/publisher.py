"""Validation gate, atomic snapshot publishing, reader-lease ref-counting & rollback."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

logger = logging.getLogger(__name__)

REQUIRED_MART_TABLES = [
    "dim_company",
    "dim_currency",
    "dim_product",
    "fact_sales_order_line",
    "fact_mrp_production",
    "mart_sales_daily",
    "mart_mrp_daily",
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def generate_snapshot_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + f"-{uuid.uuid4().hex[:6]}"


def validate_marts_duckdb(duckdb_path: Path) -> dict[str, int]:
    """Run smoke checks before publishing a snapshot."""
    if not duckdb_path.exists():
        raise FileNotFoundError(f"marts.duckdb not found: {duckdb_path}")

    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        # Confirm sandbox compatibility: self-contained DB must work with external access disabled
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
        missing = [t for t in REQUIRED_MART_TABLES if t not in tables]
        if missing:
            raise ValueError(f"Snapshot missing required Gold tables: {missing}")

        counts: dict[str, int] = {}
        for t in REQUIRED_MART_TABLES:
            counts[t] = int(con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0])  # type: ignore[index]

        if counts["dim_company"] < 1:
            raise ValueError("Validation failed: dim_company is empty")

        # Smoke KPI aggregation
        con.execute("SELECT COUNT(*), SUM(untaxed_amount_company) FROM mart_sales_daily").fetchone()
        con.execute("SELECT COUNT(*), SUM(qty_produced) FROM mart_mrp_daily").fetchone()
        return counts
    finally:
        con.close()


def publish_snapshot(
    source_root: Path,
    staging_snapshot_dir: Path,
    snapshot_id: str,
    row_counts: dict[str, int],
    source_profile: str = "synthetic",
    retention: int = 3,
) -> dict[str, Any]:
    """Validate, atomically move into snapshots/<id>, swap active.json, and GC safely."""
    marts_file = staging_snapshot_dir / "marts.duckdb"
    verified_counts = validate_marts_duckdb(marts_file)

    manifest: dict[str, Any] = {
        "snapshot_id": snapshot_id,
        "published_at": datetime.now(UTC).isoformat(),
        "odoo_version": "20.0-community",
        "source_profile": source_profile,
        "marts_sha256": _sha256_file(marts_file),
        "marts_bytes": marts_file.stat().st_size,
        "row_counts": row_counts,
        "verified_counts": verified_counts,
    }
    (staging_snapshot_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    snapshots_dir = source_root / "snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)
    final_dir = snapshots_dir / snapshot_id
    os.replace(staging_snapshot_dir, final_dir)

    # Atomic pointer swap on same filesystem
    active_pointer = source_root / "active.json"
    tmp_pointer = source_root / f".active.{uuid.uuid4().hex}.tmp"
    tmp_pointer.write_text(
        json.dumps(
            {
                "snapshot_id": snapshot_id,
                "published_at": manifest["published_at"],
                "marts_path": f"snapshots/{snapshot_id}/marts.duckdb",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    os.replace(tmp_pointer, active_pointer)
    logger.info("Atomically published snapshot %s", snapshot_id)

    gc_old_snapshots(source_root, retention=retention)
    return manifest


def get_active_snapshot(source_root: Path) -> dict[str, Any] | None:
    pointer = source_root / "active.json"
    if not pointer.exists():
        return None
    return json.loads(pointer.read_text(encoding="utf-8"))


def get_active_snapshot_manifest(source_root: Path) -> dict[str, Any] | None:
    active = get_active_snapshot(source_root)
    if not active:
        return None
    manifest_path = source_root / "snapshots" / active["snapshot_id"] / "manifest.json"
    if not manifest_path.exists():
        return None
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def list_snapshots(source_root: Path) -> list[str]:
    snapshots_dir = source_root / "snapshots"
    if not snapshots_dir.exists():
        return []
    return sorted(
        (p.name for p in snapshots_dir.iterdir() if p.is_dir() and (p / "manifest.json").exists()),
        reverse=True,
    )


def rollback_snapshot(source_root: Path, snapshot_id: str) -> dict[str, Any]:
    """Atomically repoint active.json back to a retained validated snapshot."""
    target_dir = source_root / "snapshots" / snapshot_id
    manifest_path = target_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Snapshot {snapshot_id} does not exist")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validate_marts_duckdb(target_dir / "marts.duckdb")

    active_pointer = source_root / "active.json"
    tmp_pointer = source_root / f".active.{uuid.uuid4().hex}.tmp"
    tmp_pointer.write_text(
        json.dumps(
            {
                "snapshot_id": snapshot_id,
                "published_at": manifest["published_at"],
                "marts_path": f"snapshots/{snapshot_id}/marts.duckdb",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    os.replace(tmp_pointer, active_pointer)
    logger.warning("Rolled back active snapshot to %s", snapshot_id)
    return manifest


@contextmanager
def snapshot_lease(source_root: Path, snapshot_id: str) -> Iterator[Path]:
    """Acquire a filesystem reader lease so GC never deletes an in-use snapshot."""
    lease_dir = source_root / "leases" / snapshot_id
    lease_dir.mkdir(parents=True, exist_ok=True)
    lease_file = lease_dir / f"{os.getpid()}-{uuid.uuid4().hex}.lease"
    lease_file.write_text(datetime.now(UTC).isoformat(), encoding="utf-8")
    marts_path = source_root / "snapshots" / snapshot_id / "marts.duckdb"
    try:
        yield marts_path
    finally:
        lease_file.unlink(missing_ok=True)


def has_active_leases(source_root: Path, snapshot_id: str) -> bool:
    lease_dir = source_root / "leases" / snapshot_id
    if not lease_dir.exists():
        return False
    return any(lease_dir.glob("*.lease"))


def gc_old_snapshots(source_root: Path, retention: int = 3) -> list[str]:
    """Delete snapshots older than retention window unless currently active or leased."""
    active = get_active_snapshot(source_root)
    active_id = active["snapshot_id"] if active else None
    all_snaps = list_snapshots(source_root)
    to_keep = set(all_snaps[:retention])
    if active_id:
        to_keep.add(active_id)

    deleted: list[str] = []
    for snap_id in all_snaps:
        if snap_id in to_keep:
            continue
        if has_active_leases(source_root, snap_id):
            logger.info("Skipping GC for leased snapshot %s", snap_id)
            continue
        snap_dir = source_root / "snapshots" / snap_id
        shutil.rmtree(snap_dir, ignore_errors=True)
        lease_dir = source_root / "leases" / snap_id
        if lease_dir.exists():
            shutil.rmtree(lease_dir, ignore_errors=True)
        deleted.append(snap_id)
        logger.info("Garbage-collected old snapshot %s", snap_id)
    return deleted
