# ADR 0004 — Bronze ZSTD Parquet + Prebuilt Self-Contained `marts.duckdb`

- **Status:** Accepted (Release `0.1`)
- **Decision:** Implement the medallion architecture logically without duplicating Bronze/Silver/Gold Parquet three times: persist **Bronze** as ZSTD Parquet, compute **Silver** via SQL views during build, and materialize **Gold** inside a self-contained read-only `marts.duckdb`.
- **Rationale:** Cuts disk usage and I/O vs. 3× Parquet copies, enables full mart rebuilds from Bronze without re-extracting from Odoo, and **allows `SET enable_external_access = false` at query time** (which would block querying external Parquet files directly).
- **Trade-offs:** Serving snapshot (`marts.duckdb`) is slightly larger than compressed Parquet alone (measured: 77.76 MB vs. 19.29 MB at 1M sales lines) in exchange for faster serving and tighter sandboxing.
