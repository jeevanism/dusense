# 09 — Data Quality & Testing

## 1. Automated Test Suite (Release `0.1` — All Passing)

Run via `cd backend && uv run pytest -v`:

| Test File | What It Verifies | Status |
| :--- | :--- | :--- |
| `tests/test_odoo20_schema.py` | Zero forbidden columns (`password`, `totp_secret`, `access_token`, `login`, etc.) in `mappings.yaml`; zero legacy pre-v20 tables in allow-lists; real 571-table `odoo-20/odoo_schema.sql` passes full compatibility check with all feature flags enabled | **Passing** |
| `tests/test_bronze_merge.py` | `(write_date, id)` deduplication, **partition-move cleanup** (`2026-01` → `2026-02` produces zero duplicate rows), and hard-delete ID reconciliation | **Passing** |
| `tests/test_marts_and_publisher.py` | End-to-end synthetic Bronze → `marts.duckdb` → `enable_external_access = false` sandbox query → recursive `uom_uom` (`Pallet = 48 Units`), nullable `sale_order_line.product_id` preserved, `product_category` path from `parent_path`, `stock_move.is_scrap` + reason tags, atomic publish, **active reader lease blocks GC**, GC deletes after release, and rollback | **Passing** |
| `tests/test_api_health.py` | FastAPI `/health` returns `200`, `odoo_target: 20.0-community` | **Passing** |

Static checks:
- `uv run ruff check dusense tests` — **All checks passed**
- `uv run pyright dusense` — **0 errors, 0 warnings**
- `frontend`: `bun run build` (`tsc -b && vite build`) — **Succeeded (`1.21s`)**

## 2. Live Reconciliation Checks (`odoodemo` — Odoo 20.0 Community)

Verified on `2026-12-28` via **Profile C (`pg_direct`)** using read-only role `dusense_ro` against `127.0.0.1:5432/odoodemo` (`snapshot_id = 20261228T192220Z-da4d37`):

| Metric | Live Odoo 20 (MCP `aggregate_records`) | DuSense (`marts.duckdb`) | Match |
| :--- | :---: | :---: | :---: |
| Confirmed Sales Orders (`state='sale'`, Company 1) | `19` | `19` | Exact (`0.00`) |
| Confirmed Sales Order Lines | `39` | `39` | Exact |
| Confirmed Order Value (`price_subtotal`) | `27660.50` | `Decimal('27660.5000')` | Exact (`0.0000`) |
| MRP `confirmed` (count / planned / produced) | `4 / 14.0 / 0.0` | `4 / 14.0000 / 0.0000` | Exact |
| MRP `done` (count / planned / produced) | `3 / 13.0 / 13.0` | `3 / 13.0000 / 13.0000` | Exact |
| MRP `draft` (count / planned / produced) | `1 / 1.0 / 0.0` | `1 / 1.0000 / 0.0000` | Exact |

- [x] Run `inspect_live_postgres()` against the running Odoo 20 Community DB (`odoodemo` — **passed**).
- [x] Compare `sale_order_line` row counts & untaxed totals per company between live Odoo 20 DB and `marts.duckdb` (`tolerance = 0.00` — **EXACT match: `19` orders, `39` lines, `27660.5000`**).
- [x] Verify `mrp_production` counts, `product_qty`, and `qty_producing` against live Odoo 20 Community MOs (**EXACT match across all 3 states**).
- [ ] Verify **incremental sync** delta merge (`sync` without `--full`) after creating/updating records via Odoo MCP.
- [ ] Verify **Profile B (`pg_backup_clone`)** using `pg_dump -Fc` → ephemeral scratch Postgres → `dusense.worker sync`.
- [ ] Verify FX conversion direction on real multi-currency `sale_order` rows (`currency_rate` vs `res_currency_rate`).
- [ ] Verify real `stock_move.is_scrap` + `stock_scrap_reason_tag` rows (currently 0 scrap moves in default `odoodemo`).
