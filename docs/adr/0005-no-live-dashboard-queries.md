# ADR 0005 — No Live Analytical Dashboard Queries Against Odoo

- **Status:** Accepted (Release `0.1`)
- **Decision:** `dusense-api` and `dusense-web` have **zero direct query path** to Odoo PostgreSQL. Only `dusense-worker` performs controlled, scheduled, read-only extraction via `SourceConnector` (`psycopg` + `PyArrow`).
- **Rationale:** Guarantees zero dashboard-generated analytical load on production Odoo, enables DuSense to continue working when Odoo is offline, and isolates analytical failures from ERP uptime.
- **Trade-offs:** Data freshness follows the configured batch window (default overnight `02:00`), which fits management/executive reporting.
