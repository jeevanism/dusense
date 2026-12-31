# ADR 0003 — PostgreSQL (`dusense_system`) for Application State

- **Status:** Accepted (Release `0.1`)
- **Decision:** Use **PostgreSQL** (`dusense-postgres` / `dusense_system`) as the single supported application state database rather than SQLite.
- **Rationale:** Docker Compose runs multiple writers (`dusense-api` and `dusense-worker`) touching users, roles, RLS scopes, sync watermarks, saved dashboards, chat history, export jobs, and audit logs. PostgreSQL handles concurrent transactional writes cleanly and removes dual-backend maintenance.
- **Trade-offs:** Adds one lightweight container (`postgres:17-alpine`) to Docker Compose.
