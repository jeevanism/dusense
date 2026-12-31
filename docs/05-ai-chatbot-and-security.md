# 05 — Semantic Layer, AI Chatbot & Security

## 1. One Governed Semantic Layer for Everything

Dashboards, Customer/Product Story views, the DataGrid, exports, scheduled digests, and the AI chatbot **all execute through the same governed semantic query service**. There is no duplicate KPI SQL scattered across endpoints.

### Versioned Metric Schema (YAML)

> **Financial Naming Rule:** Never label sales-order totals as "revenue." Distinguish:
> - `confirmed_order_value` — confirmed sales orders (`state IN ('sale')`), untaxed
> - `delivered_value` — value of delivered quantities
> - `invoiced_sales` — posted customer invoices net of credit notes *(when invoicing vertical is enabled)*
> - `recognised_revenue` — accounting-basis revenue *(future Finance vertical)*
> - `cash_collected` — actual customer payments *(future Finance vertical)*

```yaml
metric:
  id: confirmed_order_value
  version: 1
  owner: commercial
  label: "Confirmed Order Value"
  description: "Untaxed value of confirmed sales orders excluding cancelled orders."
  model: sales_order_lines
  grain: order_line
  aggregation: sum
  measure: untaxed_amount_company
  filters:
    order_state: ["sale"]
  currency_policy: company_currency   # or reporting_currency via FX engine
  format: currency
  required_permission: sales:read
  allowed_dimensions:
    - order_date
    - order_month
    - company
    - sales_team
    - salesperson
    - customer
    - product
    - product_category
  data_quality_checks:
    - warn_on_missing_fx_rate
```

---

## 2. Privacy-First AI Architecture (`0.4`)

```mermaid
sequenceDiagram
    participant User
    participant Web as dusense-web
    participant API as dusense-api (Auth/RBAC/RLS)
    participant LLM as Local / Approved LLM
    participant Sem as Semantic Compiler
    participant Duck as marts.duckdb (read_only)

    User->>Web: "Monthly confirmed order value by sales team in USD"
    Web->>API: POST /api/v1/ai/query (prompt + pinned snapshot_id)
    API->>API: Resolve user permissions + RLS scopes
    API->>LLM: User prompt + PERMITTED semantic catalog ONLY
    LLM-->>API: Typed Query/Widget Spec (JSON)
    API->>Sem: Validate allow-list, permissions, dimensions, limits
    Sem->>Sem: Compile parameterized SQL + inject RLS predicates
    Sem->>Duck: Run in bounded read_only pool (timeout + row cap)
    Duck-->>API: Aggregated result + snapshot_id
    API-->>Web: Grounded summary + chart/spec + SQL preview
```

### LLM Provider Policy
| Mode | Env Example | Privacy Boundary |
| :--- | :--- | :--- |
| **Local (Ollama / vLLM / llama.cpp)** | `DUSENSE_LLM_PROVIDER=ollama`, `DUSENSE_LLM_BASE_URL=http://ollama:11434` | Data stays strictly inside local/on-prem infrastructure |
| **Company-Approved Gateway** | `DUSENSE_LLM_PROVIDER=openai_compatible`, `DUSENSE_LLM_BASE_URL=https://internal-gateway/v1` | Admin-approved allow-listed URLs only; network egress restricted |
| **Disabled** | `DUSENSE_LLM_PROVIDER=disabled` | Core dashboards, DataGrid, exports & digests remain 100% functional |

> **Important prompt-privacy nuance:** While DuSense never sends raw table rows, customer master dumps, or employee records to the LLM by default, **a user's own typed question can contain confidential details** (e.g., naming a customer or quoting a target figure). The Admin UI clearly labels whether the configured endpoint is **Local** vs. **Approved External Gateway** and enforces prompt redaction/retention policies.

### AI Interaction Modes
1. **Ad-hoc Q&A in Chat:** Grounded summary grounded strictly in returned query results + chart/table + expandable **"View Compiled Spec & SQL"** inspector.
2. **Customize Active Dashboard:** Emits validated patches (date range, grouping, filters, reporting currency).
3. **Create / Edit / Pin Widgets:** Persists declarative JSON widget specs in `dusense_system` (never executable JS/HTML). Requires explicit permission (`dashboard:manage`) and user confirmation.

### AI Security Controls (Layered Defense)
1. **Treat all LLM output as untrusted input.** Parse strictly into Pydantic `WidgetQuerySpec`.
2. **Permission-filtered catalog:** Only pass metrics/dimensions the requesting user is authorized to read.
3. **Allow-list validation + server-injected RLS:** Inject `WHERE company_id IN (...)` and team/warehouse scopes in the compiler — never in prompts.
4. **Grounded explanations:** Commentary references actual returned aggregates; never invent figures.
5. **Resource budgets:** Bounded execution pool, row caps, query timeout, and DuckDB `interrupt()` cancellation.
6. **Verified by testing:** Security boundaries are validated with automated prompt-injection & RLS isolation tests (no absolute claims of "impossible to bypass").

---

## 3. Security Architecture & Trust Boundaries

| Boundary | Controls |
| :--- | :--- |
| **Network** | TLS termination at reverse proxy, private Docker/VPC network between `dusense-api`, `dusense-postgres`, and Odoo; restricted outbound egress for LLM endpoints. |
| **Authentication** | Standalone accounts in `dusense_system` (works when Odoo is offline). Argon2id password hashes, HTTP-only Secure SameSite JWT cookies with refresh rotation, session expiry, login rate limiting. Optional OIDC/SSO adapter. |
| **Authorization (RBAC + RLS + Columns)** | **Deny-by-default.** Permissions, row-level filters (`allowed_company_ids`, `allowed_sales_team_ids`, `allowed_warehouse_ids`, `allowed_workcenter_ids`), and sensitive-column checks (`cost:read`) enforced uniformly across dashboards, DataGrid, AI, exports, cached results, and scheduled digests. |
| **DuckDB Runtime Sandbox** | Self-contained read-only `marts.duckdb`, `read_only=True`, `enable_external_access = false`, `lock_configuration = true`, bounded threads/memory, timeout watchdog. |
| **Storage & Secrets** | Protected Docker volumes, encrypted source DB credentials at rest (`DUSENSE_SECRET_KEY`), explicit extraction column allow-lists (no Odoo passwords, tokens, or private messages). |
| **Auditability** | Log logins, permission/config changes, sync runs, AI prompts & compiled SQL, and exports in `dusense_system.audit_log`. |

> [!IMPORTANT]
> **Standalone RBAC Notice:** DuSense does **not** automatically inherit Odoo's `ir.rule` record rules. Administrators must explicitly assign DuSense roles and row-level scopes before granting user access. Default scope is **deny-by-default**.

### Starter Role Templates
| Role | Permissions | Typical RLS Scope |
| :--- | :--- | :--- |
| **Admin** | All + `admin:sync`, `admin:users`, `admin:llm` | All |
| **Executive (CEO / CFO)** | `sales:read`, `mrp:read`, `cost:read`, `export:run`, `ai:use`, `dashboard:manage` | All companies (or assigned group) |
| **Sales Head** | `sales:read`, `export:run`, `ai:use`, `dashboard:manage` | Assigned companies + sales teams |
| **Plant Head** | `mrp:read`, `cost:read`, `export:run`, `ai:use`, `dashboard:manage` | Assigned companies + warehouses / work centers |
| **Viewer** | `sales:read` and/or `mrp:read` | Narrow assigned scope |

*(Roles are fully editable templates; custom roles can combine any permissions and scopes.)*
