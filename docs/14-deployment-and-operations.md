# 14 — Deployment & Operations Guide

## 1. Local & Single-Host Docker Compose (`v0.5+`)

```bash
cp .env.example .env
# Edit DUSENSE_SECRET_KEY, DUSENSE_SYSTEM_DB_PASSWORD, DUSENSE_ADMIN_PASSWORD,
# and optional DUSENSE_SOURCE_* / DUSENSE_LLM_* / DUSENSE_SMTP_* settings.

docker compose up --build -d

# Initialize dusense_system tables & seed starter roles/admin
docker compose exec dusense-api uv run --no-sync python -m dusense.worker init-db

# Optional: run Alembic migrations explicitly
docker compose exec dusense-api uv run --no-sync alembic upgrade head

# Demo mode (no live Odoo required): generate 1M synthetic Odoo 20 rows
docker compose exec dusense-worker uv run --no-sync python -m dusense.worker synthetic --sales-lines 1000000
```

Enable the optional local Ollama LLM container:
```bash
docker compose --profile ai-local up -d
```

## 2. Production Hardening Checklist
- **TLS:** Terminate HTTPS at Caddy / Nginx / Traefik in front of `dusense-web` and set `DUSENSE_COOKIE_SECURE=true`.
- **Secrets:** Generate a strong 32+ byte `DUSENSE_SECRET_KEY`; never commit `.env` or real Odoo dumps (`odoo-20/` is gitignored).
- **Source Isolation:** Connect `dusense-worker` **only** to a PostgreSQL read replica (`pg_replica`) or nightly backup clone (`pg_backup_clone`) using a dedicated `dusense_ro` role with `default_transaction_read_only = on`.
- **Outbound Egress:** Restrict `dusense-api` and `dusense-worker` outbound network access strictly to configured SMTP, approved Slack webhook URLs, and approved LLM gateways.

## 3. Backup, Restore & Snapshot Rollback
- **System DB (`dusense_system`):** Standard PostgreSQL nightly backup (`pg_dump -Fc dusense_system > dusense_system.dump`).
- **Analytical Data (`dusense_data` volume):** Back up `/data/sources/<source>/bronze/` (durable raw Parquet archive). `marts.duckdb` snapshots can always be rebuilt cleanly from Bronze via `uv run python -m dusense.worker build`.
- **Instant Rollback:** In **Sync & System** UI (or `uv run python -m dusense.worker rollback <snapshot_id>`), atomically repoint `active.json` to any retained validated snapshot.

## 4. Future Scaling Paths
- **AWS / Kubernetes:** Store `bronze/` & `snapshots/` on S3/MinIO, use Amazon RDS for `dusense_system`, scale `dusense-api` as stateless pods behind ALB/Ingress, and run `dusense-worker` as a Kubernetes CronJob.
- **Enterprise Hosting (Out of Open-Source Scope):** Odoo.sh and Odoo Online are not included in the Community open-source release; custom/commercial connectors can plug into `SourceConnector` if needed.
