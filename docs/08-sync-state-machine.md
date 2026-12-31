# 08 — Sync State Machine & Publishing Lifecycle

**Status:** Implemented core primitives in Release `0.1` (`dusense/etl/{extractor,bronze,marts,publisher}.py`); PostgreSQL job/watermark persistence wiring lands in `0.2`.

---

## 1. Snapshot & Sync Job States

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> INSPECTING: Start sync
    INSPECTING --> FAILED: Incompatible schema / forbidden legacy table
    INSPECTING --> EXTRACTING: Compatible Odoo 20 Community
    EXTRACTING --> MERGING_BRONZE: All allow-listed batches fetched
    EXTRACTING --> FAILED: Timeout / circuit breaker / connection error
    MERGING_BRONZE --> BUILDING_MARTS: Dedup + partition-move cleanup complete
    BUILDING_MARTS --> VALIDATING: marts.duckdb checkpointed
    VALIDATING --> FAILED: Smoke check / checksum / table check failed
    VALIDATING --> PUBLISHED: Atomic os.replace(active.json)
    PUBLISHED --> GC_COMPLETE: Retain last N + skip leased snapshots
    FAILED --> [*]
    GC_COMPLETE --> [*]
```

## 2. Guarantees Implemented in `0.1`

1. **Composite Incremental Merge (`bronze.py`):**
   - Queries incremental tables using `(write_date, id) >= (watermark - overlap, last_id)` ordered deterministically (`extractor.py`).
   - Deduplicates incoming rows by primary key `id`, retaining the newest `(write_date, id)`.
   - **Partition-move cleanup:** Before writing updated partitions, existing rows whose `id` appears in the incoming batch are dropped across *all* existing `year/month` partitions — preventing duplicate records when a date column moves from one month to another.
2. **Hard-Delete Reconciliation (`reconcile_deletes_bronze`):**
   - Small dimensions/config tables use `sync_mode: full` (atomic full directory swap captures deletes every run).
   - Large fact tables periodically fetch live primary-key IDs (`extract_table_ids`) and drop missing rows from Bronze Parquet atomically.
3. **Atomic Publishing (`publisher.py`):**
   - Validation runs against `staging/<snapshot_id>/marts.duckdb` using `read_only=True` and `enable_external_access = false`.
   - Generates SHA-256 checksum & manifest (`manifest.json`), moves directory atomically into `snapshots/<snapshot_id>/`, then swaps `active.json` via `os.replace`.
   - Failed builds **never** touch the previously active snapshot.
4. **Reader-Lease Ref-Counting & Rollback:**
   - Queries acquire a filesystem lease (`leases/<snapshot_id>/<pid>-<uuid>.lease`) via `snapshot_lease()`.
   - `gc_old_snapshots()` keeps the last `DUSENSE_SNAPSHOT_RETENTION` snapshots (default `3`), always keeps the active snapshot, and **skips any snapshot with an active lease**.
   - `rollback_snapshot()` atomically repoints `active.json` to any retained validated snapshot.
5. **Deferred Watermark Commit (Wired in `0.2` with `dusense_system`):**
   - Watermark rows in PostgreSQL `table_sync_state` will advance **only** after `PUBLISHED` succeeds.
