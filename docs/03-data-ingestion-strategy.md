# 03 — Data Ingestion Strategy

**Core promise:** *Zero dashboard-generated analytical queries against production Odoo, with controlled and configurable ingestion workloads.*

*(Note: No database extraction method has literally "zero" infrastructure cost — even streaming replication carries WAL/I/O overhead. DuSense makes extraction workloads explicit, bounded, and observable.)*

---

## 1. PostgreSQL Extraction Approaches Compared

| Method | Freshness | Source DB Impact | Hard Deletes | Consistency | Complexity | Verdict for DuSense (24h Window) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. PostgreSQL Read Replica + Nightly Extract** | Overnight (configurable) | Low on primary (standard WAL replication); monitor replica lag & recovery conflicts | Yes (full small tables + ID diff reconciliation) | Snapshot-consistent where feasible | Medium | **Recommended Production Default** |
| **2. Existing Backup / Snapshot Clone → Extract** | Overnight (exact backup point-in-time) | **No live connection** to prod/replica (uses existing RDS/EBS snapshot or `pg_basebackup`) | Yes | **Exact point-in-time across all tables** | Low–Medium (automated on AWS) | **Best Maximum-Isolation Option** |
| **3. Fresh Nightly `pg_dump` solely for BI** | Overnight | **High** (long MVCC snapshot blocks `VACUUM`, causes table/index bloat on busy DBs) | Yes | Exact snapshot | Low | **Avoid for large busy DBs** *(reusing an already-taken backup file is fine)* |
| **4. Direct Off-Peak Read-Only Extract** | Overnight (`02:00` default) | Low–Moderate (CPU/RAM/I/O during extraction window) | Yes (with periodic ID reconciliation) | Eventually consistent across tables unless snapshotted | **Very Low** | **Best Starter for Small DBs (`<10 GB`)** |
| **5. Log-Based CDC (Debezium + Kafka)** | Sub-second | Low (logical WAL slot; risk of disk fill if consumer stalls) | Yes | Event-ordered | **Very High** | **Out of Scope for V1** (overkill for 24h window) |

---

## 2. Supported Phase 1 Ingestion Profiles

All three profiles implement the same `SourceConnector` contract inside `dusense-worker`:

- **Profile A — `pg_replica` *(Recommended Production Default)*:** Connects strictly to a PostgreSQL streaming read replica using `dusense_ro`. Monitors replication lag and handles `serialization_failure` / recovery-conflict retries cleanly.
- **Profile B — `pg_backup_clone` *(Maximum Isolation — AWS/Strict Ops)*:** Runs extraction against an ephemeral PostgreSQL instance restored from an existing nightly RDS/EBS snapshot or `pg_basebackup`, then drops the clone after `marts.duckdb` is validated and published.
- **Profile C — `pg_direct` *(Simple Starter for Small/Medium DBs)*:** Connects directly to Odoo PostgreSQL during an off-peak window (default `02:00`) using strict connection/time/batch limits. Clearly warns in Admin UI if run during business hours or on large DBs.

### Extraction Engine Choice
- **Default:** **`psycopg` (v3) + `PyArrow`**. Gives explicit, predictable control over source SQL, server-side cursors, batching, `SET TRANSACTION READ ONLY`, `statement_timeout`, `lock_timeout`, max connections, load throttling, and graceful cancellation.
- **Optional Accelerator:** DuckDB's PostgreSQL scanner may be enabled for **Profile B** (isolated backup clones) where maximum bulk read throughput is safe.

### Default Source Protection Guardrails

| Setting | Default | Env / Admin Config |
| :--- | :--- | :--- |
| Source access mode | `READ ONLY` | Enforced via DB role `dusense_ro` + `default_transaction_read_only = on` |
| Max source connections | `2` | `DUSENSE_SOURCE_MAX_CONNECTIONS` |
| Batch size | `50,000` rows | `DUSENSE_SOURCE_BATCH_SIZE` |
| Statement timeout | `120 s` | `DUSENSE_SOURCE_STATEMENT_TIMEOUT_S` |
| Lock timeout | `5 s` | `DUSENSE_SOURCE_LOCK_TIMEOUT_S` |
| Max extraction window | `120 min` | `DUSENSE_SOURCE_MAX_WINDOW_MIN` |
| Default schedule | `02:00` (configured TZ) | Admin UI / Cron |
| Retry & circuit breaker | Exponential backoff + abort on repeated failures | Never hammer an unhealthy source |
| Dashboard → Odoo path | **Disabled** | Hard architectural invariant |

---

## 3. Incremental Sync Edge Cases (Mandatory Rules)

A naive `WHERE write_date > last_watermark` breaks on real ERP databases. DuSense enforces four rules:

1. **Composite Watermark + Overlap + Deferred Commit:**
   - Extract using `(write_date, id)` ordering with a configurable overlap window (default `15 min`, configurable for long-running transactions).
   - Deduplicate by primary key `id` keeping the latest `write_date`.
   - **Advance `table_sync_state` watermark ONLY AFTER the new snapshot is validated and atomically published.** Failed syncs never lose changes.
2. **Partition-Move Cleanup (No Duplicate Revenue):**
   - If an updated record changes its partition key (e.g., `order_date` corrected from January → February), the Bronze merge **deletes/replaces the previous row by `id` from its old partition** before writing the updated row into February.
3. **Dependency-Aware Mart Rebuilds:**
   - Dimension edits (e.g., renaming a customer in `res_partner`, moving a product to a new `product_category`, updating FX rates or work center costs) do **not** update `write_date` on historical `sale_order_line` / `mrp_production` rows.
   - Because Gold `marts.duckdb` is rebuilt from Bronze Parquet (or invalidated via dependency graph), historical reports always reflect updated dimensions cleanly without stale pre-joined names.
4. **Hard Deletes & Reconciliation:**
   - Small dimensions/config tables: full overwrite each sync (captures deletes automatically).
   - Large fact tables: incremental sync + scheduled **ID-set reconciliation** (default weekly on large DBs, nightly on replicas/clones) to remove hard-deleted IDs from Bronze Parquet.
5. **Cross-Table Consistency Guarantees:**
   - **Profile B (Backup Clone):** Exact point-in-time consistency across all tables.
   - **Profile A (Read Replica):** Snapshot-consistent where feasible without triggering replica recovery conflicts.
   - **Profile C (Direct Off-Peak):** Eventually consistent across tables; validation checks flag orphaned foreign keys or mismatched header/line counts before publish.

---

## 4. Odoo 20 Schema Inspection & Column Allow-Lists

- **Never run `SELECT *`:** Every table uses an explicit **column allow-list** defined in `odoo/versions/v20/mappings.yaml`. Passwords, session tokens, private chatter messages, and unnecessary personal data are **never extracted** (supports data minimisation).
- **Runtime compatibility check (`schema_inspector.py`):** Queries `information_schema.columns` and `ir_module_module` (if permitted) to detect:
  - Odoo version (`20.0` Community check — reject/warn on unsupported versions).
  - Installed Community modules (`sale`, `mrp`, `stock`, optional `sale_margin`, etc.).
  - Exact column names & data types (detecting optional custom `x_*` fields or missing addon columns).
- **Graceful schema evolution:** Record extracted schema in `manifest.json`; missing *optional* columns disable only dependent metrics rather than crashing the sync.

---

## 5. Bronze Parquet Storage Standards

- **Compression:** `ZSTD` (best compression + DuckDB scan speed).
- **Partitioning:** Partition large fact tables by `year/month` on immutable or managed partition keys (avoid daily partitions on small DBs to prevent tiny-file sprawl).
- **Sorting:** Sort row groups by `(company_id, date_bucket, id)` for efficient row-group min/max pruning.
- **Target file size:** `64 MB – 256 MB` per file at large scale.

---

## 6. Commercial / Custom Connector Note

- **Odoo.sh and Odoo Online (SaaS)** are excluded from the free open-source Community Edition roadmap, since those hosting platforms target Odoo Enterprise.
- The pluggable `SourceConnector` interface is retained so custom or paid Enterprise connectors (backup archive ingestion or API extraction) can be built cleanly on top of the same Bronze Parquet layout if demanded.
