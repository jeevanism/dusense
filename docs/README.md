# DuSense Documentation

**DuSense** — *Make sense of your Odoo data.*  
`CONNECT → SENSE → UNDERSTAND → ACT`

> **DuSense** is an open-source, self-hosted business intelligence and analytics platform for **Odoo 20 Community Edition**, transforming operational ERP data into interactive dashboards, high-performance data grids, business reports and privacy-first AI-assisted insights.

*Odoo runs the business. DuSense analyses the business.*

---

## Locked Project Decisions

| Decision | Locked Choice |
| :--- | :--- |
| **Official Product Name** | **DuSense** |
| **Tagline** | *Make sense of your Odoo data.* |
| **Repository Name** | `dusense` |
| **Python Package** | `dusense` |
| **Environment Variables** | `DUSENSE_*` |
| **Docker Services** | `dusense-api`, `dusense-web`, `dusense-worker`, `dusense-postgres` (+ optional `ollama` profile) |
| **Application Database** | `dusense_system` (PostgreSQL) |
| **Source Read-Only User** | `dusense_ro` |
| **Analytical Data Volume** | `dusense_data` |
| **ERP Compatibility** | **Odoo 20 Community Edition ONLY** (no v16–19 compatibility; no Enterprise dependencies) |
| **Product Model** | Open-source, self-hosted (not SaaS) |
| **License** | **MIT License** |
| **Architecture Style** | Modular monolith + dedicated ingestion/scheduler worker |
| **Backend** | Python + FastAPI + Pydantic v2 |
| **Frontend** | React + TypeScript + Vite + TanStack Query + TanStack Table + Apache ECharts |
| **Analytics & Storage** | **DuckDB** (prebuilt read-only `marts.duckdb`) + **ZSTD Parquet** (Bronze raw history) |
| **Ingestion Default** | `psycopg` + `PyArrow` (controlled read-only extraction; DuckDB PG scanner optional for isolated clones) |
| **Initial Verticals** | **Sales** (0.2) and **Manufacturing** (0.3 — Core then Advanced) |
| **Management Consolidation** | Multi-company & multi-currency **management reporting** foundation (`DECIMAL` precision) |
| **AI / LLM Policy** | Optional, **local-first** (Ollama / vLLM) or **company-approved OpenAI-compatible gateway** only |
| **Access Control** | Standalone Auth (Argon2id + JWT) + **RBAC** + **server-enforced RLS** (works when Odoo is offline) |
| **Exports & Digests** | CSV, Parquet, Excel, PDF + scheduled email (SMTP) / Slack digests |
| **Deployment** | **Docker Compose** (v1); S3-compatible storage + RDS + Kubernetes in future phases |
| **Release Discipline** | Staged internal releases: `0.1 → 0.2 → 0.3 → 0.4 → 0.5 → 1.0` |

## Odoo 20 Community Compatibility Policy

- Exclusively target **Odoo 20 Community Edition**.
- **No** backward compatibility code for Odoo 16–19.
- **No** dependency on Odoo Enterprise-exclusive modules.
- Validate all schema mappings against **actual Odoo 20 Community databases** via schema inspection.
- Support optional Community modules and custom fields (`x_*` / addon columns) through runtime schema detection.
- Retain the pluggable `SourceConnector` interface for future custom connectors *(Odoo.sh and Odoo Online are excluded from the open-source Community scope)*.

---

## Documentation Index

1. [01-product-requirements.md](./01-product-requirements.md) — Vision, hosting roadmap, personas, Sales & Manufacturing KPI definitions, Setup/Sync UX, RBAC, exports, and honest benchmark targets.
2. [02-architecture.md](./02-architecture.md) — Modular monolith architecture, Bronze Parquet + prebuilt `marts.duckdb` medallion storage, atomic publishing, snapshot ref-counting, concurrency/resource budgets, and Docker → AWS/K8s path.
3. [03-data-ingestion-strategy.md](./03-data-ingestion-strategy.md) — Business-case comparison of Read Replica vs. Backup Clone vs. `pg_dump` vs. Direct Extract vs. CDC, `psycopg` + `PyArrow` guardrails, incremental edge cases, and schema inspection.
4. [04-odoo20-data-model.md](./04-odoo20-data-model.md) — **Verified** Odoo 20 Community schema mapping (against `odoo-20/odoo_schema.sql`), star schema, `DECIMAL` financial types, `ASOF JOIN` multi-currency reporting, and recursive `uom_uom` conversion.
5. [05-ai-chatbot-and-security.md](./05-ai-chatbot-and-security.md) — Versioned semantic layer, local/approved LLM privacy rules, prompt-injection & sandboxing defenses, standalone Auth, deny-by-default RBAC/RLS, and column allow-lists.
6. [06-roadmap-and-repo-plan.md](./06-roadmap-and-repo-plan.md) — Full stack & dev tooling (`uv`, `Ruff`, `Pyright`, `Alembic`, `pytest`, `Vitest`, OpenAPI client), `dusense` repository layout, and staged release gates (`0.1 → 1.0`).
7. [07-docs-checklist.md](./07-docs-checklist.md) — **Living release-gate checklist** tracking deferred engineering specs (`api-contracts`, `sync-state-machine`, `security-threat-model`, etc.) and ADRs so nothing is forgotten as each phase finishes.
