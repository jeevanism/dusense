# ADR 0008 — Modular Monolith + Dedicated Worker

- **Status:** Accepted (Release `0.1`)
- **Decision:** Structure DuSense as a **modular monolith** (`dusense-api` + `dusense-worker` sharing the `dusense` Python package) rather than microservices.
- **Rationale:** Avoids premature distributed-systems overhead (message brokers, service meshes, duplicated contracts) for a self-hosted open-source BI tool while preserving clean internal module boundaries (`core`, `odoo`, `etl`, `db`, `semantic`, `ai`, `exports`, `api`).
- **Trade-offs:** Revisit horizontal splitting only when user concurrency or multi-node ingestion requires AWS/Kubernetes scaling.
