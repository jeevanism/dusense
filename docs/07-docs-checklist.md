# 07 — Living Documentation & Release-Gate Checklist

> **Rule:** At the end of **every release / phase** (`0.1` → `1.0`), review this checklist before starting the next phase. Tick items only when the document matches the **actual implemented code and verified test results** — never speculative drafts.

---

## Core Specs & Repo Files

- [x] `docs/README.md` — Locked decisions, branding (`DuSense`), Odoo 20 Community compatibility policy
- [x] `docs/01-product-requirements.md` — PRD, hosting phases, KPI definitions, benchmark targets
- [x] `docs/02-architecture.md` — Modular monolith, Bronze Parquet + `marts.duckdb`, atomic publish, ref-counting
- [x] `docs/03-data-ingestion-strategy.md` — Profiles A/B/C, `psycopg` + `PyArrow` guardrails, incremental edge cases
- [x] `docs/04-odoo20-data-model.md` — **Verified** against `odoo-20/odoo_schema.sql` (571 tables)
- [x] `docs/05-ai-chatbot-and-security.md` — Semantic layer, local-first AI policy, RBAC/RLS
- [x] `docs/06-roadmap-and-repo-plan.md` — Stack, tooling, repo layout, release roadmap (`0.1 → 1.0`)
- [x] Root `LICENSE` — **MIT License** *(due: `0.1`)*
- [x] Root `README.md` — Quickstart (`docker compose up`), reproducible benchmark summary *(updated for `0.1`; update every release)*
- [x] Root `llms.txt` — Concise LLM/agent context index, boundaries, and key entry points *(update on every release/architectural change)*

---

## Deferred Engineering Specs (Author Alongside Code)

| Status | Document | Owner Release | Trigger / Scope |
| :--- | :--- | :--- | :--- |
| [x] | `docs/08-sync-state-machine.md` | **`0.1`** | Document real job states, `(write_date, id)` watermark advancement, partition-move cleanup, ID reconciliation, retries, failure recovery & idempotency |
| [x] | `docs/09-data-quality-and-testing.md` | **`0.1` / `0.2`** | Initial `0.1` tests passing + verified `odoo_schema.sql` check; live row-level reconciliation pending in `0.2`/`0.3` |
| [x] | `docs/10-api-contracts.md` | **`0.2`** | Matches implemented `/api/v1/*` routes, auth cookies, DataGrid, exports & system endpoints |
| [x] | `docs/11-ui-ux-specification.md` | **`0.2`** | Navigation map, filter bar, Sales Overview, Customer/Product Story workflows, DataGrid & Sync Monitor |
| [x] | `docs/12-security-threat-model.md` | **`0.2` / `0.4`** | Updated with `0.4` LLM prompt-injection, egress & RLS threat model |
| [x] | `docs/13-performance-benchmarks.md` | **`0.1` / `1.0`** | Populated with real `1M`-row measured results (`0.1`); `10M`/`50M` & concurrency matrix pending |
| [x] | `docs/14-deployment-and-operations.md` | **`0.5` / `1.0`** | Initial `0.5` Compose, TLS, backup/restore, rollback & AWS/K8s scaling guide |
| [x] | `docs/15-acceptance-criteria.md` | **`0.2` / `1.0`** | Acceptance criteria for `0.1` & `0.2` |
| [x] | `docs/16-contributing-and-governance.md` | **`1.0`** | Contribution guide, extension points, doc-gate rule & security reporting |

---

## Architecture Decision Records (`docs/adr/`)

Create concise 1-page ADRs when each decision is exercised in code:

- [x] `docs/adr/0001-fastapi-and-react.md` *(due: `0.2`)*
- [x] `docs/adr/0002-duckdb-analytical-engine.md` *(due: `0.1`)*
- [x] `docs/adr/0003-postgresql-application-state.md` *(due: `0.1`)*
- [x] `docs/adr/0004-bronze-parquet-and-prebuilt-marts.md` *(due: `0.1` — records lean medallion choice & `enable_external_access=false` rationale)*
- [x] `docs/adr/0005-no-live-dashboard-queries.md` *(due: `0.1`)*
- [x] `docs/adr/0006-governed-semantic-layer.md` *(due: `0.2`)*
- [x] `docs/adr/0007-local-first-ai.md` *(due: `0.4`)*
- [x] `docs/adr/0008-modular-monolith.md` *(due: `0.1`)*
- [x] `docs/adr/0009-snapshot-publishing-and-refcounting.md` *(due: `0.1`)*
- [x] `docs/adr/0010-odoo20-community-only.md` *(due: `0.1`)*

---

## Per-Release Doc Gate

### Release `0.1` — Foundation & Data Engine
- [x] `LICENSE` (MIT) committed
- [x] `docs/08-sync-state-machine.md` written & matches worker code
- [x] Initial `docs/09-data-quality-and-testing.md` verified against `odoo-20/odoo_schema.sql` *(live DB row-count reconciliation scheduled in `0.2`)*
- [x] Initial `docs/13-performance-benchmarks.md` populated with real `1M` measurements *(`10M`+ & concurrency pending)*
- [x] ADRs `0002`, `0003`, `0004`, `0005`, `0008`, `0009`, `0010` written
- [x] Root `README.md` v0.1 quickstart written

### Release `0.2` — Sales Analytics MVP
- [x] `docs/10-api-contracts.md` matches implemented `/api/v1/*` routes
- [x] `docs/11-ui-ux-specification.md` reflects actual routes & workflows
- [x] Initial `docs/12-security-threat-model.md` (Auth, RBAC, RLS, DuckDB sandbox)
- [x] `docs/15-acceptance-criteria.md` updated for `0.2`
- [x] ADRs `0001`, `0006` written

### Release `0.3` — Manufacturing & Multi-Company
- [x] `docs/04-odoo20-data-model.md` already verified against `odoo-20/odoo_schema.sql` (`stock_move.is_scrap`, `stock_scrap_reason_tag`, `sale_line_id`, `is_outdated_bom`)
- [x] Update `docs/09-data-quality-and-testing.md` with live `odoodemo` Sales & MRP exact reconciliation results *(FX & scrap tag live checks pending)*
- [x] Update `docs/10-api-contracts.md` & `docs/11-ui-ux-specification.md` for MRP + currency switcher
- [x] Update `docs/15-acceptance-criteria.md` for `0.3`

### Release `0.4` — Conversational Analytics (Local-First AI)
- [x] Update `docs/12-security-threat-model.md` with LLM prompt-injection & egress controls
- [x] ADR `0007-local-first-ai.md` written
- [x] `docs/10-api-contracts.md`, `docs/11-ui-ux-specification.md` & `docs/15-acceptance-criteria.md` updated for `0.4`
- [ ] Update `docs/05-ai-chatbot-and-security.md` with live tested local Ollama model notes once run locally

### Release `0.5` — Reporting & Automation
- [x] Draft `docs/14-deployment-and-operations.md` (Compose, TLS, SMTP/Slack, backup/rollback & AWS/K8s)
- [x] Update `docs/10-api-contracts.md` for XLSX/PDF exports, digests & audit-logs endpoints
- [x] Update `docs/15-acceptance-criteria.md` for `0.5`

### Release `1.0` — Production-Ready Open-Source Release
- [ ] Expand `docs/13-performance-benchmarks.md` with `10M`/`50M` & concurrency results *(1M measured & published)*
- [x] `docs/14-deployment-and-operations.md` covers Compose, TLS, backup/restore, rollback & AWS/K8s
- [x] `docs/15-acceptance-criteria.md` & `docs/16-contributing-and-governance.md` updated for `1.0.0-beta.1`
- [x] Root `README.md` & `CONTRIBUTING.md` finalized with measured benchmarks & local preview instructions
