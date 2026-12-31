# DuSense (`v1.0.0-beta.1`)

**Make sense of your Odoo data.**  
`CONNECT → SENSE → UNDERSTAND → ACT`

> **DuSense** is an open-source, self-hosted business intelligence and analytics platform built specifically for **Odoo 20 Community Edition**. It extracts operational ERP data into a fast, read-only analytical layer, built on **Apache Parquet** and **DuckDB**, and turns it into interactive dashboards, high-performance data grids, scheduled business reports, and privacy-first AI-assisted insights.

*Odoo runs the business. DuSense analyses the business.*

**Live Interactive Demo (sample data):** [dusense-demo.pages.dev](https://dusense-demo.pages.dev/) *(static frontend preview hosted on Cloudflare Pages, no live Odoo or DuckDB backend required)*

![DuSense Sales Executive Overview (interactive demo with sample data)](./screens/dusense.png)

---

## What Is DuSense?

Odoo excels at day-to-day ERP operations (sales orders, stock moves, manufacturing, invoicing). However, running heavy historical reporting, cross-module joins, and large table explorations directly against Odoo's live PostgreSQL database can slow down production and limit how far you can slice your data.

DuSense solves this by giving your organization an **independent analytical platform** that sits alongside Odoo:
- It extracts only approved, read-only columns from Odoo on a schedule, so **zero dashboard queries ever hit your live ERP**.
- It stores historical snapshots as compressed **Apache Parquet** files and serves prebuilt **DuckDB** analytics databases for sub-second speed.
- It keeps working **even when Odoo is offline** and stays entirely inside your own infrastructure.

---

## Why Is It Useful for Business?

| Team / Role | How DuSense Helps |
| :--- | :--- |
| **CEOs & Managing Directors** | One consolidated executive view of sales growth, customer and product performance, manufacturing output, and on-time delivery across companies. |
| **Finance Controllers** | Clear separation between *confirmed order value* and *delivered value* (never conflated with recognised revenue), exact `DECIMAL` money math, multi-currency management reporting, and board-ready exports. |
| **Sales Heads & Managers** | Track order trends, period-over-period deltas, channel mix, **Customer Stories** (including staleness/drop-off alerts), and **Product Stories**, plus fast filtering over millions of order lines. |
| **Plant & Production Managers** | Monitor manufacturing order (MO) status, planned vs. produced quantities, schedule delays, scrap quantities and reasons, outdated BoMs, and expected vs. real work center durations. |
| **Odoo Admins & Developers** | Guided Odoo 20 compatibility checks, safe read-only extraction profiles, sync monitoring, zero-downtime snapshot publishing, one-click rollback, and full RBAC/RLS governance, without maintaining fragile custom Odoo reporting modules. |

---

## Core Features

- **Sales Analytics:** Executive overview with period-over-period comparisons, channel mix, **Customer Story** and **Product Story** drill-downs, and multi-currency management reporting (`ASOF JOIN` rate conversion with missing-rate warnings).
- **Manufacturing (MRP) Analytics:** Core production KPIs (on-time %, planned vs. produced, scrap qty & reasons, outdated BoMs), `cost:read`-gated costing metrics, work center duration analysis, **MO Detail Story** with sales-order traceability, and a tabbed MO / Component Moves explorer.
- **High-Performance DataGrids:** Server-side filtering, sorting, grouping, column selection, and virtualized scrolling over large order-line and MRP datasets using **TanStack Table** and **TanStack Virtual**.
- **Privacy-First Local AI (Optional):** Works in `disabled`, `ollama` (local/offline), or company-approved `openai_compatible` mode. The LLM never generates raw SQL against Odoo tables; it produces a strict, validated `WidgetQuerySpec` compiled through the exact same permission-checked semantic layer as dashboards. Includes a transparent **Spec & SQL** inspector and **Pin to Dashboard** widgets.
- **Exports & Scheduled Digests:** Export data to **CSV**, **Parquet**, **Excel (`.xlsx`)**, and **PDF**, pinned to a consistent data snapshot. Schedule automated **email (SMTP)** and **Slack webhook** digests.
- **Security & Governance:** Standalone authentication (**Argon2id** + **JWT** HTTP-only cookies), deny-by-default **RBAC** and **Row-Level Security (RLS)** (by company, sales team, warehouse, and work center), column allow-lists (no passwords, tokens, or secrets extracted), and audit logs.
- **Reliable Sync & Zero-Downtime Publishing:** Three read-only PostgreSQL extraction profiles (`pg_replica`, `pg_backup_clone`, `pg_direct`), composite `(write_date, id)` incremental merging, partition-move cleanup, hard-delete reconciliation, atomic `active.json` snapshot swaps, reader-lease garbage collection, and one-click rollback.

---

## How It Works (Architecture & Data Pipeline)

DuSense follows a **lean medallion architecture** designed to stay small on disk, rebuild cleanly without re-querying Odoo, and serve queries safely inside a sandbox:

```mermaid
flowchart LR
    Odoo["Odoo 20 PostgreSQL\n(Read-Only: Replica / Clone / Off-Peak)"]
    Extract["dusense-worker\n(psycopg + PyArrow)"]
    Bronze["Bronze Layer\nApache Parquet (ZSTD)"]
    Silver["Silver Layer\nSQL Views (Typed & Cleaned)"]
    Gold["Gold Serving Layer\nSelf-Contained marts.duckdb"]
    API["dusense-api (FastAPI)\nAuth, RBAC/RLS, Semantic Layer"]
    UI["dusense-web (React 19)\nDashboards, DataGrids, AI"]

    Odoo --> Extract --> Bronze --> Silver --> Gold --> API --> UI
```

1. **Bronze (Apache Parquet, ZSTD compressed):** Durable, immutable raw history of allow-listed Odoo columns partitioned on disk (`bronze/<table>/year=.../month=.../`). Enables full rebuilds of analytical marts without hitting Odoo again and keeps storage compact (19.29 MB for 1M synthetic sales lines).
2. **Silver (SQL Views during build):** Cleans, deduplicates, flattens JSONB, enforces exact `DECIMAL` financial types, and normalizes Odoo 20 UoMs during the mart build, avoiding a second redundant copy on disk.
3. **Gold (Self-Contained `marts.duckdb`):** Prebuilt star-schema dimensions, fact tables, and daily rollups served strictly `read_only=True` with `enable_external_access = false` for security.
4. **Atomic Publishing:** Every new snapshot is built in `staging/`, validated (checksums + smoke queries), moved into `snapshots/<snapshot_id>/`, and activated by atomically swapping `active.json` (`os.replace`). Failed syncs never affect live dashboards, and active reader leases prevent garbage collection from deleting an in-use snapshot.

---

## Technologies Used & Rationale

Every technology choice aims to keep self-hosting **simple, fast, secure, and inexpensive**, with no heavy data warehouse cluster or message broker required.

### Data, Storage & Ingestion
| Technology | Role | Why It Was Chosen |
| :--- | :--- | :--- |
| **Apache Parquet (ZSTD)** | Bronze historical archive | Columnar, strongly typed, and heavily compressed. Stores raw allow-listed Odoo history cheaply on disk (or S3/MinIO later) and enables rebuilding downstream marts without re-querying production Odoo. |
| **DuckDB** | Embedded OLAP query engine (`marts.duckdb`) | Delivers sub-100 ms aggregations on 1M+ rows with **zero extra database cluster to operate**, ideal for self-hosted teams. Natively supports `DECIMAL`, recursive CTEs (for Odoo UoM trees), `ASOF JOIN` (for FX rates), Parquet, and strict read-only sandboxing (`enable_external_access = false`). |
| **Apache Arrow (`PyArrow`)** | In-memory columnar data & Parquet writer | Bridges PostgreSQL extraction and Parquet writing efficiently with exact typed schemas (e.g., `decimal128(38, 12)` for Odoo `numeric` columns), avoiding Python row-by-row bottlenecks. |
| **`psycopg` (v3)** | Read-only Odoo PostgreSQL extraction | Modern, fast PostgreSQL driver used with explicit connection limits, timeouts, and column allow-lists so extraction stays gentle on source databases. |

### Backend & Application State
| Technology | Role | Why It Was Chosen |
| :--- | :--- | :--- |
| **Python 3.12 + FastAPI + Pydantic v2** | API server & modular monolith | Unifies ETL, DuckDB querying, semantic validation, exports, and AI orchestration in one strongly typed Python codebase with automatic OpenAPI docs. |
| **PostgreSQL (`dusense_system`)** | Application state database | Handles concurrent transactional writes from both `dusense-api` and `dusense-worker` (users, roles, RLS scopes, sync watermarks, saved dashboards, chat history, digests, audit logs) reliably without SQLite lock contention. |
| **SQLAlchemy 2 + Alembic** | ORM & database migrations | Standard, safe schema management and versioned migrations for `dusense_system`. |
| **APScheduler** | Background scheduling | Runs scheduled syncs, reconciliation, snapshot cleanup, and email/Slack digests inside `dusense-worker` without needing Celery/Redis/RabbitMQ. |
| **Argon2 (`argon2-cffi`) + PyJWT** | Standalone authentication | Industry-standard password hashing and HTTP-only cookie JWT auth so DuSense stays secure and usable even when Odoo is offline. |
| **YAML Semantic Layer** | Metric & RLS definitions | Centralizes KPI definitions, permissions, and currency rules in `backend/dusense/semantic/models/*.yaml` so dashboards, DataGrids, exports, digests, and AI always calculate the **exact same numbers**. |
| **`openpyxl` + `ReportLab`** | Excel & PDF exports | Reliable, pure-Python report generation for `.xlsx` spreadsheets and `.pdf` summaries with no headless browser dependency. |

### Frontend
| Technology | Role | Why It Was Chosen |
| :--- | :--- | :--- |
| **React 19 + TypeScript + Vite 6** | Interactive web UI | Fast developer experience, strong end-to-end type safety, and clean component architecture with optimized vendor chunk splitting. |
| **TanStack Query v5** | Data fetching & caching | Coordinates snapshot-pinned API queries, loading/error states, and caching across dashboard widgets smoothly. |
| **TanStack Table v8 + TanStack Virtual v3** | High-performance DataGrids | Powers server-side filtering, sorting, grouping, and smooth virtualized scrolling over large sales and manufacturing tables without freezing the browser. |
| **Apache ECharts 5** | Charts & visual analytics | Crisp, interactive BI visualizations that work well with declarative JSON widget specs (including AI-generated widgets). |
| **Tailwind CSS v4 + Lucide Icons** | Styling & iconography | Clean, maintainable utility styling with minimal runtime overhead. |

### AI, Tooling & Deployment
| Technology | Role | Why It Was Chosen |
| :--- | :--- | :--- |
| **Ollama / OpenAI-compatible gateway (optional)** | Local-first conversational AI | Financial and manufacturing data is sensitive. Optional local models keep prompts and data on your own infrastructure, and structured `WidgetQuerySpec` outputs eliminate raw Text-to-SQL hallucination and RBAC bypass risks. |
| **`uv` & `bun`** | Python & JS tooling | Fast, deterministic dependency locking and script execution across backend (`uv.lock`) and frontend (`bun.lock`). |
| **Ruff, Pyright & pytest** | Code quality & testing | Fast linting/formatting, static type checking, and automated verification of schemas, Parquet merges, DuckDB sandboxing, RLS, FX, AI safety, and exports. |
| **Docker / Podman Compose** | Deployment | Simple, reproducible self-hosted stack (`dusense-web`, `dusense-api`, `dusense-worker`, `dusense-postgres`, plus optional `ollama` profile). |

For the full reasoning and trade-offs behind each decision, see the Architecture Decision Records in [docs/adr/](./docs/adr/).

---

## Scope & Key Design Boundaries

- **Odoo 20 Community Edition only:** Verified against a 571-table Odoo 20 Community schema dump (no legacy v16–19 branches, no Enterprise-exclusive module dependencies).
- **Strictly read-only:** Never writes back to Odoo.
- **Self-hosted & open source (MIT):** Not a multi-tenant commercial SaaS platform.
- **Management reporting (not statutory accounting):** No statutory P&L, balance sheet, cash-flow statement, or intercompany eliminations in v1.0.

---

## Measured Performance & Verification

*Synthetic benchmark (`DuckDB 2.0.1`, 4 threads, `read_only=True`, `enable_external_access=false`). Full details in [docs/13-performance-benchmarks.md](./docs/13-performance-benchmarks.md):*

| Metric / Query | Result |
| :--- | :---: |
| Bronze **ZSTD Parquet** (`1M` sales lines + `50k` MOs + `150k` moves) | **19.29 MB** |
| Self-contained Gold **`marts.duckdb`** | **77.76 MB** |
| Executive Sales Summary (daily rollup) | **2.05 ms** cold / **3.74 ms** warm |
| Monthly Sales Trend (`1M`-row scan) | **64.52 ms** cold / **54.80 ms** warm |
| Top 20 Customers (`1M`-row scan) | **34.00 ms** cold / **30.36 ms** warm |
| DataGrid Slice (`LIMIT 100 OFFSET 5000`) | **17.30 ms** cold / **17.50 ms** warm |
| MRP Summary (`50k` MOs) | **3.77 ms** cold / **2.88 ms** warm |

- **Live Odoo 20 Community verification:** Profile C (`pg_direct`) sync via `dusense_ro` against `odoodemo` matched Odoo **exactly** (`19` confirmed SOs, `39` lines, `27660.5000` subtotal, and all `8` MOs across `draft`, `confirmed`, and `done`). See [docs/09-data-quality-and-testing.md](./docs/09-data-quality-and-testing.md).
- **Still pending before large-scale production rollouts:** live incremental delta sync test, Profile B (`pg_backup_clone`) and Profile A (read replica) verification, multi-currency & scrap-tag live checks, live local Ollama notes, and `10M`/`50M`-row concurrency benchmarks.

---

## Quick Start (Run Locally)

### Option 1: Fastest Local Preview (`uv` + `bun`, No Docker Required)

Run **2 terminals** from the repository root:

**Terminal 1: Generate 1M synthetic rows & start FastAPI (`uv`):**
```bash
export DUSENSE_DATA_DIR="$PWD/data"
export DUSENSE_SYSTEM_DB_URL_OVERRIDE="sqlite:///$PWD/data/dev_preview.db"
export DUSENSE_SECRET_KEY="$(openssl rand -hex 32)"
export DUSENSE_DEMO_AUTO_SEED=true
export DUSENSE_ADMIN_EMAIL="you@example.com"        # replace with your email
export DUSENSE_ADMIN_PASSWORD="your-strong-pass"   # replace with your own password

cd backend
uv run python -m dusense.worker synthetic --sales-lines 1000000
uv run python -m dusense.worker init-db
uv run uvicorn dusense.main:app --reload --port 8000
```

**Terminal 2: Start React UI (`bun`):**
```bash
cd frontend
bun install
bun run dev
```

- **App UI:** `http://localhost:5173`
- **Sign in:** with the `DUSENSE_ADMIN_EMAIL` and `DUSENSE_ADMIN_PASSWORD` you set above
- **API OpenAPI docs:** `http://localhost:8000/docs`

> **Note:** Production deployments should always use **PostgreSQL (`dusense_system`)** via Docker/Podman Compose below.

### Option 2: Full Stack with Docker / Podman Compose (`dusense-postgres` Included)

```bash
cp .env.example .env
# Fill in DUSENSE_SYSTEM_DB_PASSWORD, DUSENSE_SECRET_KEY, DUSENSE_ADMIN_EMAIL, and DUSENSE_ADMIN_PASSWORD in .env
docker compose up --build -d   # or: podman compose up --build -d
docker compose exec dusense-api uv run --no-sync python -m dusense.worker init-db
docker compose exec dusense-worker uv run --no-sync python -m dusense.worker synthetic --sales-lines 1000000
```

- **App UI:** `http://localhost:3000`
- Add `--profile ai-local` to include the optional local **Ollama** container.

---

## Documentation & Contributing

- **Documentation hub:** [docs/README.md](./docs/README.md)
- **Product requirements & business KPIs:** [docs/01-product-requirements.md](./docs/01-product-requirements.md)
- **System architecture & medallion storage:** [docs/02-architecture.md](./docs/02-architecture.md)
- **Ingestion strategy (Profiles A/B/C):** [docs/03-data-ingestion-strategy.md](./docs/03-data-ingestion-strategy.md)
- **Odoo 20 data model mapping:** [docs/04-odoo20-data-model.md](./docs/04-odoo20-data-model.md)
- **AI & security model:** [docs/05-ai-chatbot-and-security.md](./docs/05-ai-chatbot-and-security.md)
- **Architecture Decision Records (ADRs):** [docs/adr/](./docs/adr/)
- **Release-gate checklist:** [docs/07-docs-checklist.md](./docs/07-docs-checklist.md)
- **Contributing guide:** [CONTRIBUTING.md](./CONTRIBUTING.md)
- **License:** [MIT License](./LICENSE)
