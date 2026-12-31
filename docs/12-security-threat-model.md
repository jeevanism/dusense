# 12 — Security Threat Model (Initial — Release `0.2`)

*(Will be expanded in Release `0.4` with LLM prompt-injection & egress test results.)*

## Trust Boundaries

1. **Browser → `dusense-api`:** Untrusted inputs, cookies/tokens, filter strings, sort columns, search terms.
2. **`dusense-api` → `dusense-postgres` (`dusense_system`):** Transactional app state (Argon2id hashes, roles, RLS scopes, audit logs).
3. **`dusense-api` → `marts.duckdb`:** Read-only analytical engine (`enable_external_access = false`, `lock_configuration = true`).
4. **`dusense-worker` → Odoo 20 PostgreSQL:** Controlled read-only extraction (`dusense_ro`, explicit column allow-lists, no dashboard access).

## Mitigations Implemented in `0.2`

| Threat | Mitigation | Verified By |
| :--- | :--- | :--- |
| **SQL Injection** | Parameterized DuckDB queries (`?` placeholders); allow-listed metric IDs, dimension IDs, and `ALLOWED_SORT_COLUMNS` | `test_semantic_and_rls.py` |
| **Broken Object / Row-Level Authorization (RLS bypass)** | Unconditional server-side injection of `company_id IN (...)` & `team_id IN (...)` in `build_sales_rls_clauses()` across Overview, Customer Story, Product Story, DataGrid, and Exports. **Empty list `[]` injects `1 = 0` (deny-by-default).** | `test_semantic_and_rls.py`, `test_auth_and_api_v2.py` |
| **Sensitive Column Leakage (`cost:read`)** | `margin_value` metric and `margin_txn`/`purchase_price_txn` DataGrid/export columns stripped unless `cost:read` permission is present | `test_semantic_and_rls.py`, `test_auth_and_api_v2.py` |
| **Credential Brute-Force / Weak Hashing** | Argon2id password hashing + HTTP-only SameSite=Lax JWT cookies + sliding-window login rate limiter + audit logging of failed logins | `test_auth_and_api_v2.py` |
| **DuckDB Filesystem / SSRF Escape** | Self-contained `marts.duckdb`, `read_only=True`, `enable_external_access = false`, `lock_configuration = true`, bounded semaphore pool, `conn.interrupt()` timeout watchdog | `test_marts_and_publisher.py` |
| **Odoo Data Over-Collection** | Explicit allow-lists in `mappings.yaml`; excludes `password`, `totp_secret`, `access_token`, `login`, `signature`, default-excluded partner PII | `test_odoo20_schema.py` |

## Known Limitations / Hardening Before `1.0`
- In-memory login rate limiter should move to Redis/Postgres for multi-replica deployments.
- Add CSRF origin checks & TLS reverse-proxy deployment guide in `14-deployment-and-operations.md`.
- Secret encryption at rest (`DUSENSE_SECRET_KEY`) for stored Odoo connector credentials lands with Admin Setup Wizard UI.

## Release `0.4` — AI / LLM Threats & Mitigations
| Threat | Mitigation | Verified By |
| :--- | :--- | :--- |
| **Prompt Injection → Arbitrary SQL** | LLM never writes executable SQL; `WidgetQuerySpec` uses `extra="forbid"` + strict allow-list validation | `test_ai_and_widgets.py` |
| **LLM-Assisted Privilege Escalation** | Permission-filtered catalog excludes unauthorized metrics/models from prompt; server re-checks RBAC (`cost:read`, `sales:read`, `mrp:read`) before compilation | `test_ai_and_widgets.py` |
| **Cross-Company RLS Bypass via AI / Shared Widgets** | Server unconditionally intersects `company_id IN (...)` & `team_id IN (...)`; shared widgets re-execute under the *viewer's* own Principal | `test_ai_and_widgets.py` |
| **LLM API Key Leakage** | `/api/v1/ai/status` exposes only provider/privacy_mode/model_name, never `DUSENSE_LLM_API_KEY` | `test_ai_and_widgets.py` |
| **Hallucinated Numbers** | Explanations generated deterministically from returned DuckDB rows | `orchestrator.py` |
| **External Data Egress** | Default is `disabled`; `ollama` keeps prompts local; UI displays explicit privacy warning for `approved_external` gateways | `AiAssistantPage.tsx` |
