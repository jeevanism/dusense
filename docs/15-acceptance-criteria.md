# 15 — Acceptance Criteria (Releases `0.1` & `0.2`)

## Release `0.1` — Foundation & Data Engine ✅
- [x] `mappings.yaml` validated against real 571-table `odoo-20/odoo_schema.sql` with zero forbidden columns/tables.
- [x] Bronze ZSTD Parquet handles `(write_date, id)` dedup, partition-move cleanup, and hard-delete reconciliation.
- [x] Self-contained `marts.duckdb` executes cleanly with `read_only=True` and `enable_external_access=false`.
- [x] Atomic snapshot publish (`os.replace`) and reader-lease ref-count GC verified.
- [x] Real 1M-row synthetic benchmark recorded in `13-performance-benchmarks.md`.

## Release `0.2` — Sales Analytics MVP
- [x] `uv run pytest -v` passes all 14 unit, RLS, FX, auth, story, DataGrid, and export tests.
- [x] `uv run ruff check dusense tests` passes with 0 errors.
- [x] `uv run pyright dusense` passes with 0 errors.
- [x] `cd frontend && bun install && bun run build` confirmed by user (`5.47s`).
- [x] Denied-by-default RLS (`allowed_company_ids=[]`) verified returning 0 rows.
- [x] Non-`cost:read` role blocked from `margin_value` and stripped of `margin_txn`/`purchase_price_txn` in DataGrid & exports.
- [x] Executive Overview, Customer Story, Product Story, DataGrid, and CSV/Parquet export all pin to one `snapshot_id`.
- [x] Zero references to `confirmed_revenue` in metrics catalog.

## Release `0.3` — Manufacturing & Multi-Company ✅
- [x] `uv run pytest -v` passes all 16 Sales + Manufacturing + FX + RLS + Auth tests.
- [x] `uv run ruff check dusense tests` passes with 0 errors.
- [x] `uv run pyright dusense` passes with 0 errors.
- [x] `cd frontend && bun run build` succeeds cleanly (`5.25s`).
- [x] `sales:read`-only user receives `403` on MRP endpoints; `mrp:read`-only user stripped of `cost:read` metrics/columns.
- [x] `stock_move.is_scrap` + scrap reason tags, `is_outdated_bom`, `sale_line_id` traceability, and `ASOF JOIN` USD/GBP conversion verified.

## Release `0.4` — Conversational Analytics (Local-First AI) ✅
- [x] `uv run pytest -v` passes all 18 tests (incl. AI prompt-injection, privilege-escalation, RLS, and shared-widget tests).
- [x] `uv run ruff check dusense tests` passes with 0 errors.
- [x] `uv run pyright dusense` passes with 0 errors.
- [x] `cd frontend && bun run build` succeeds cleanly (`2.53s`).
- [x] Disabled LLM mode returns `503` while dashboards, DataGrids, and exports stay functional.
- [x] `/api/v1/ai/status` never exposes `DUSENSE_LLM_API_KEY`.

## Release `0.5` — Reporting & Automation ✅
- [x] `uv run pytest -v` passes all 19 tests (incl. XLSX/PDF export, digest, webhook-masking, and audit-log tests).
- [x] `uv run ruff check dusense tests` passes with 0 errors.
- [x] `uv run pyright dusense` passes with 0 errors.
- [x] `cd frontend && bun run build` succeeds cleanly (`4.99s`).
- [x] Non-`cost:read` XLSX/PDF exports exclude `margin_txn`/`purchase_price_txn`; non-admin receives `403` on `/api/v1/system/audit-logs`.

## Release `1.0` — Open-Source Polish & Governance *(Ready for Final Verification)*
- [x] Version set to `1.0.0-beta.1` (Public Beta), `CONTRIBUTING.md`, `docs/16-contributing-and-governance.md`, and `README.md` with measured 1M-row benchmarks written.
- [x] Vite vendor chunk-splitting (`echarts`, `tanstack`, `react`) added in `vite.config.ts`.
- [ ] Final `uv` + `bun` check verified by user.
- [ ] Future live verification items (outside `1.0` synthetic scope): connect `dusense_ro` to live Odoo 20 DB (`http://localhost:8020`), run 10M/50M concurrency benchmarks, and test live local Ollama model.
