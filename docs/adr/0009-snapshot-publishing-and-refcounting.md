# ADR 0009 — Immutable Snapshot Publishing & Reader-Lease Ref-Counting

- **Status:** Accepted (Release `0.1`)
- **Decision:** Build every new `marts.duckdb` in isolation inside `staging/`, validate checksum + smoke queries, move into `snapshots/<snapshot_id>/`, atomically swap `active.json` with `os.replace`, and protect in-use snapshots with filesystem reader leases before garbage collection.
- **Rationale:** Failed syncs never corrupt active dashboards; all charts on a dashboard pin to one `snapshot_id` for consistency; long-running exports never crash mid-read when a new snapshot publishes; rollback is an atomic pointer swap.
- **Trade-offs:** Retains `N` snapshots on disk (default `N = 3`).
