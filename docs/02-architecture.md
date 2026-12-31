# 02 — System Architecture

**Architectural style:** Modular monolith with a dedicated data ingestion worker, an embedded OLAP engine (DuckDB), immutable analytical snapshots, and a governed semantic layer.

---

## 1. High-Level Architecture

```mermaid
flowchart LR
    subgraph Source["Source Tier (Phase 1 — Odoo 20 Community)"]
        OdooPG["Odoo 20 PostgreSQL\n(Replica / Backup Clone / Off-Peak Direct)"]
        Synth["Synthetic Odoo 20\nGenerator (Demo / Benchmarks)"]
    end

    subgraph Worker["dusense-worker (Python)"]
        Inspector["Odoo 20 Schema Inspector\n& Compatibility Check"]
        Connector["SourceConnector\n(psycopg + PyArrow)"]
        Builder["Medallion Builder\n(Bronze Parquet -> marts.duckdb)"]
        Publisher["Validator & Atomic Publisher\n(active.json + Ref-Count GC)"]
        Sched["Scheduler\n(Sync & Email/Slack Digests)"]
    end

    subgraph Storage["dusense_data Volume (S3/MinIO in future)"]
        Bronze["Bronze Parquet\n(raw allow-listed history, ZSTD)"]
        Snap["Immutable Snapshot\n(marts.duckdb + manifest.json)"]
    end

    subgraph App["Application Tier (Docker Compose)"]
        SysDB["dusense-postgres\n(dusense_system DB)"]
        API["dusense-api (FastAPI)\nAuth, RBAC/RLS, Semantic Layer,\nBounded DuckDB Query Pool, Exports"]
        AI["AI Orchestrator\n(Ollama / vLLM / Approved Gateway)"]
    end

    subgraph UI["Presentation Tier"]
        Web["dusense-web (React + TS)\nDashboards, Story Views,\nTanStack Grid, ECharts, Chat"]
    end

    OdooPG --> Inspector
    Inspector --> Connector
    Connector --> Builder
    Synth --> Builder
    Builder --> Bronze
    Builder --> Snap
    Snap --> Publisher
    Publisher --> API
    Sched --> Connector
    Sched --> API
    SysDB <--> API
    SysDB <--> Worker
    AI <--> API
    API <--> Web
```

---

## 2. Services & Responsibilities

| Service / Component | Technology | Responsibility |
| :--- | :--- | :--- |
| **`dusense-web`** | React 19, TypeScript, Vite, Nginx | Executive dashboards, Customer/Product story views, virtualized server-side DataGrid, AI assistant drawer, Setup Wizard, Sync Monitor, Benchmark Centre. |
| **`dusense-api`** | Python 3.12, FastAPI, Pydantic v2, Uvicorn | Single boundary for Auth, RBAC/RLS, governed semantic queries, DataGrid slicing, exports, AI orchestration, sync status, and admin endpoints. |
| **`dusense-worker`** | Python 3.12, `psycopg`, PyArrow, DuckDB, APScheduler | Odoo 20 schema inspection, controlled extraction, incremental merge + reconciliation, Bronze Parquet & `marts.duckdb` build, validation, atomic publish, scheduled digests, snapshot GC. |
| **`dusense-postgres`** | PostgreSQL (`dusense_system`) | **Application state only**: users, Argon2id hashes, roles, RLS scopes, connectors, sync jobs/watermarks, saved dashboards, widgets, chat history, export jobs, scheduled digests, audit logs. |
| **`dusense_data`** | Persistent Docker volume (future: S3/MinIO) | Immutable Bronze Parquet archive, versioned `marts.duckdb` snapshots, staging workspace, temp spill directory, generated export files. |
| **`ollama`** *(optional)* | Ollama Compose profile (`--profile ai-local`) | Self-hosted local LLM runtime for 100% offline/on-prem conversational analytics. |

---

## 3. Medallion Storage Architecture (Lean — No 3× Duplication)

To stay lean on disk and fast to rebuild, DuSense uses **logical medallion layers** materialized cleanly without duplicating every table three times as Parquet:

| Layer | Physical Storage | Purpose |
| :--- | :--- | :--- |
| **Bronze** | Immutable **ZSTD Parquet** files (`bronze/<table>/...`) | Column-allow-listed raw history extracted from Odoo 20. Enables full `marts.duckdb` rebuilds without re-hitting Odoo. |
| **Silver** | **SQL views / staging CTEs** inside `marts_build.duckdb` | Cleaned, typed (`DECIMAL` money), deduplicated, `JSONB`-flattened, UoM-normalized entities. |
| **Gold (Serving)** | Materialized tables inside self-contained **`marts.duckdb`** | Star-schema dimensions, facts, and daily pre-aggregated summary marts. Served strictly `read_only=True` with `enable_external_access = false`. |

> **Why a prebuilt self-contained `marts.duckdb`?**  
> Setting DuckDB `enable_external_access = false` blocks reading *external* Parquet files from disk. Serving Gold marts from a self-contained read-only `marts.duckdb` makes that security sandbox work cleanly with zero runtime conflict, while Bronze Parquet remains the durable system-of-analytics archive for rebuilds and history.

### Volume Layout

```text
/data/                                  # Mounted as dusense_data
├── sources/
│   └── odoo-main/
│       ├── bronze/                     # Durable allow-listed raw Parquet history
│       │   ├── sale_order/year=2026/month=12/part-0.parquet
│       │   ├── sale_order_line/...
│       │   └── ...
│       ├── snapshots/
│       │   ├── 2026-12-28T020000Z/
│       │   │   ├── marts.duckdb        # Self-contained read-only serving DB
│       │   │   └── manifest.json       # Row counts, schema versions, watermarks, checksums
│       │   └── 2026-12-29T020000Z/
│       └── active.json                 # Atomically swapped active snapshot pointer
├── staging/                            # In-progress extracts & marts_build.duckdb
├── exports/                            # Temporary generated CSV/XLSX/Parquet/PDF files
└── temp/                               # DuckDB disk-spill directory
```

---

## 4. Atomic Publishing, Snapshot Pinning & Ref-Counting

1. **Isolated Build:** `dusense-worker` writes new Bronze Parquet updates and builds `/data/staging/<snapshot_id>/marts.duckdb` + `manifest.json`. If anything fails, the staging directory is discarded and the active snapshot remains untouched.
2. **Validation Gate:** Before publish, verify manifest checksums, required tables/columns, non-zero dimension sanity checks, and smoke KPI queries.
3. **Atomic Activation:** Move validated snapshot directory into `snapshots/<snapshot_id>/` and atomically overwrite `active.json` via `os.replace` on the same POSIX filesystem.
4. **Snapshot Pinning:**
   - Every dashboard load resolves one `snapshot_id` so all charts on screen agree to the exact same point in time.
   - Cache keys always include `snapshot_id` + `user_rls_hash` + `query_spec_hash`.
   - Long-running exports pin to the `snapshot_id` active when requested.
5. **Safe Garbage Collection (Ref-Counting):**
   - Active API queries and export jobs register a lightweight in-flight reader lease (process memory / Postgres lease row for cross-container exports).
   - Retention cleanup (default: keep last `N = 3` snapshots) **never deletes** a snapshot with an active reader lease.
   - One-click rollback simply repoints `active.json` to a retained snapshot.

---

## 5. DuckDB Concurrency & Resource Safeguards

DuckDB supports **one writer OR multiple concurrent `read_only=True` readers**, bounded in practice by CPU, RAM, and I/O.

- **Explicit per-request connections:** Never share a single global DuckDB connection across FastAPI worker threads.
- **Bounded query execution pool:** Configure `DUSENSE_QUERY_MAX_CONCURRENCY` (e.g., 4–8 concurrent DuckDB queries per API worker) with a queue timeout (`429` / retry hint when saturated) so bursts cannot OOM the container.
- **Per-connection limits:** Explicit `threads`, `memory_limit`, `temp_directory`, `enable_external_access = false`, and `lock_configuration = true`.
- **Query cancellation watchdog:** Enforce `DUSENSE_QUERY_TIMEOUT_SECONDS` (e.g., 10s for charts, 30s for DataGrid slices, 120s for background exports) using `conn.interrupt()`.

---

## 6. Scaling Path (Laptop → Large Enterprise)

| Tier | Approx. Fact Rows | Memory / Storage | Configuration |
| :--- | :--- | :--- | :--- |
| **Demo / Small** | `< 1M` rows | 2–4 GB RAM | Single Docker Compose host |
| **Medium** | `1M – 20M` rows | 4–8 GB RAM | Partition Bronze by `year/month`; sort row groups by `(company_id, date, dim)`; pre-aggregated daily marts in `marts.duckdb` |
| **Large** | `20M – 200M+` rows | 16–32 GB RAM + SSD spill | Cursor/keyset DataGrid pagination; DuckDB `temp_directory` spill; daily/monthly rollup marts; dedicated worker memory budget |
| **AWS / Kubernetes (Future)** | `200M+` rows / high concurrency | S3/MinIO + RDS Postgres + K8s | Move `bronze/` & `snapshots/` to S3 (NVMe cache per API pod); managed RDS for `dusense_system`; horizontal stateless `dusense-api` pods; `dusense-worker` as CronJob |
