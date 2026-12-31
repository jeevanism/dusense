# ADR 0002 — DuckDB as the Embedded Analytical Engine

- **Status:** Accepted (Release `0.1`)
- **Decision:** Use **DuckDB** (embedded inside `dusense-api` and `dusense-worker`) as the OLAP engine instead of running a separate ClickHouse/Trino/Snowflake cluster.
- **Rationale:** Zero extra database cluster to operate for self-hosted SMEs; sub-100ms aggregations on 1M-row facts (measured in `docs/13-performance-benchmarks.md`); native `DECIMAL`, recursive CTEs, `ASOF JOIN` for FX lookups, and seamless Parquet read/write.
- **Trade-offs:** Single-writer model requires atomic snapshot publishing (`ADR 0009`). Concurrent query load must be bounded via semaphore, thread/memory limits, and timeout watchdog.
