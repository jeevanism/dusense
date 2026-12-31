# 06 — Roadmap, Tech Stack & Repository Plan

## 1. Final Technical Stack & Dev Tooling

| Layer | Technology |
| :--- | :--- |
| **Backend & ETL** | Python 3.12, **FastAPI**, Pydantic v2, **`psycopg` (v3)**, **PyArrow**, **DuckDB**, **SQLAlchemy 2**, **Alembic**, **APScheduler** |
| **Application DB** | **PostgreSQL** (`dusense_system`) |
| **Analytical Storage** | **Bronze ZSTD Parquet** + prebuilt self-contained read-only **`marts.duckdb`** |
| **Frontend** | **React 19**, **TypeScript**, **Vite**, **TanStack Query**, **TanStack Table v8**, **TanStack Virtual**, **Apache ECharts**, **Tailwind CSS**, **shadcn/ui**, `react-grid-layout` (in `0.4`) |
| **Exports** | DuckDB native CSV/Parquet, Polars/`openpyxl` (XLSX), WeasyPrint/Playwright (PDF) |
| **AI Adapter** | OpenAI-compatible client supporting **Ollama**, **vLLM**, **LiteLLM**, Azure/internal approved gateways, or **disabled** |
| **Auth** | Argon2id + JWT HTTP-only cookies (+ optional OIDC/SSO hook) |
| **Deployment** | **Docker Compose** (`dusense-web`, `dusense-api`, `dusense-worker`, `dusense-postgres`, optional `ollama` profile) |
| **Quality & Tooling** | **`uv`** (ALL Python & FastAPI deps/commands), **`bun`** (ALL frontend install/dev/build/test commands instead of `npm`), **`Ruff`** (lint/format), **`Pyright`** (types), **`pytest`**, **`Vitest`**, **OpenAPI-generated TS client**, **GitHub Actions** *(add **Playwright** E2E & **OpenTelemetry** once `0.2+` stabilizes)* |

---

## 2. Repository Structure (`dusense`)

```text
dusense/
├── docs/                                # Core specs (updated per release)
├── backend/
│   ├── pyproject.toml                   # uv + Ruff + Pyright + pytest config
│   ├── alembic/                         # Migrations for dusense_system (PostgreSQL)
│   ├── dusense/
│   │   ├── main.py                      # FastAPI entrypoint
│   │   ├── core/                        # DUSENSE_* config, auth, RBAC/RLS, audit, logging
│   │   ├── db/
│   │   │   ├── system_db.py             # SQLAlchemy 2 models (dusense_system)
│   │   │   └── duckdb_engine.py         # Snapshot pin/ref-count, bounded read_only pool, interrupt watchdog
│   │   ├── odoo/
│   │   │   ├── schema_inspector.py      # Runtime information_schema & module detection
│   │   │   ├── capabilities.py          # Feature flags for optional modules/columns
│   │   │   └── versions/
│   │   │       └── v20/                 # Odoo 20 Community ONLY mappings.yaml + transforms
│   │   ├── etl/
│   │   │   ├── connectors/              # base.py, pg_replica.py, pg_backup_clone.py, pg_direct.py
│   │   │   ├── extractor.py             # psycopg + PyArrow bounded extraction + allow-lists
│   │   │   ├── bronze.py                # ZSTD Parquet writer, (write_date, id) merge, partition-move cleanup
│   │   │   ├── marts.py                 # Silver views -> Gold marts.duckdb builder
│   │   │   ├── publisher.py             # Validation gate, atomic os.replace active.json, ref-count GC
│   │   │   ├── synthetic.py             # Odoo 20 realistic generator (1M default, 10M+ flag)
│   │   │   └── benchmark.py             # Reproducible Postgres vs Parquet/DuckDB suite
│   │   ├── semantic/
│   │   │   ├── models/                  # sales.yaml, manufacturing.yaml (versioned)
│   │   │   ├── validator.py             # Allow-list, permission, dimension & limit checks
│   │   │   └── compiler.py              # Spec -> parameterized DuckDB SQL + RLS + FX ASOF JOIN
│   │   ├── ai/                          # Local/approved LLM providers & orchestrator (0.4)
│   │   ├── exports/                     # CSV/Parquet (0.2), XLSX/PDF (0.5)
│   │   ├── api/                         # Versioned /api/v1/* routes
│   │   └── worker.py                    # Scheduled sync, reconciliation, GC & digests
│   └── tests/                           # Unit, reconciliation, sync edge-case & RLS tests
├── frontend/
│   ├── src/
│   │   ├── api/                         # OpenAPI-generated TS client + TanStack Query hooks
│   │   ├── auth/                        # Standalone login & route/permission guards
│   │   ├── components/
│   │   │   ├── datagrid/                # Virtualized server-side TanStack Table explorer
│   │   │   ├── charts/                  # Apache ECharts declarative renderer
│   │   │   ├── chat/                    # AI assistant drawer + spec/SQL preview (0.4)
│   │   │   └── layout/                  # Shell, company/currency switcher, snapshot badge
│   │   └── pages/                       # Setup, Sync Monitor, Sales, Story Views, MRP, DataGrid, Benchmarks, Admin
│   └── Dockerfile
├── docker-compose.yml                   # dusense-web, dusense-api, dusense-worker, dusense-postgres, optional ollama
├── .env.example                         # DUSENSE_* variables
├── .github/workflows/                   # CI: Ruff, Pyright, pytest, Vitest, Docker build
└── README.md
```

---

## 3. Staged Release Roadmap (Keep Vision, Ship Incrementally)

| Release | Theme | Exit Criteria / Key Deliverables |
| :--- | :--- | :--- |
| **`0.1`** | **Foundation — Data Engine** | Repo scaffold + `docker-compose.yml` (`dusense-postgres`, `dusense-api`, `dusense-worker`, `dusense-web`). Verify `odoo/versions/v20/` schema mappings against a real Odoo 20 Community DB (or flag unverified fields explicitly). `synthetic.py` (1M default, 10M+ flag), `psycopg` + `PyArrow` extractor, Bronze Parquet with partition-move cleanup, prebuilt `marts.duckdb`, atomic publish + ref-count GC, `benchmark.py`. |
| **`0.2`** | **Sales Analytics MVP** | Standalone Auth (Argon2id + JWT), RBAC/RLS (`dusense_system` + Alembic), Setup Wizard + Compatibility Check + Sync Monitor UI, versioned `sales.yaml` semantic engine (`confirmed_order_value`, `delivered_value`, AOV, conversion), Executive Sales Dashboard, Customer/Product Story drill-downs, virtualized **Sales DataGrid**, CSV/Parquet export. |
| **`0.3`** | **Manufacturing & Multi-Company** | `0.3a` **Manufacturing Core** (MO status, planned vs. produced, delays, component moves, work order durations) + MRP DataGrid. `0.3b` **Manufacturing Advanced** (historical BOM variance, unit cost, valuation variance — gated on reconciliation tests). Verified **multi-company & multi-currency** `ASOF JOIN` management reporting + missing-rate warnings. Additional ingestion profiles tested. |
| **`0.4`** | **Conversational Analytics (Local-First AI)** | Ollama / vLLM / approved OpenAI-compatible provider adapter, governed `WidgetQuerySpec` orchestration, transparent SQL/spec preview, active dashboard customization, pin/save/arrange widgets (`react-grid-layout`), prompt-injection & RLS isolation test suite. |
| **`0.5`** | **Reporting & Automation** | Background Excel (`.xlsx`) & PDF exports (pinned to `snapshot_id`), scheduled email (SMTP) & Slack digests inside `dusense-worker`, enhanced audit/admin monitoring, Playwright E2E coverage & OpenTelemetry hooks. |
| **`1.0`** | **Production-Ready Open-Source Release** | Full security review, live Odoo 20 Community reconciliation suite, backup/restore & upgrade guide, published multi-tier benchmark results in root `README.md`, and AWS S3 + RDS + Kubernetes deployment reference. *(Odoo.sh / Odoo Online excluded from open-source Community scope.)* |

> **Documentation Principle:** Author focused companion specs (`api-contracts.md`, `sync-state-machine.md`, `security-threat-model.md`, and concise ADRs under `docs/adr/`) **as each release implements them**. Track every pending doc update in [07-docs-checklist.md](./07-docs-checklist.md) and review it as a mandatory gate at the end of each release.

---

## 4. Locked Meta-Decisions & Remaining Minor Item

1. **Open-source license:** **MIT License** *(locked — create `LICENSE` file in `0.1` scaffold)*.
2. **Live Odoo 20 Community schema:** **Verified** against local `odoo-20/odoo_schema.sql` (PostgreSQL 19.0 dump, 571 tables, instance at `http://localhost:8020`). Runtime `schema_inspector.py` checks will also run against the live instance during `0.1`.
3. **Default local LLM model** for optional `--profile ai-local` (pick before `0.4`, e.g., `qwen2.5:7b` / `qwen2.5-coder:7b` or env-only).
