# Contributing to DuSense

Thanks for contributing to **DuSense** (*Make sense of your Odoo data.*)!

## Core Rules
- **Odoo 20 Community Edition only** — do not add v16–19 backward-compatibility branches or Enterprise-only dependencies.
- **Read-only toward Odoo** — zero write-back and zero dashboard-generated queries against live Odoo PostgreSQL.
- **Tooling:**
  - Always use **`uv`** for all Python & FastAPI dependencies, tests, linting, typechecking, and server runs.
  - Always use **`bun`** (not `npm`) for all frontend install, dev, and build commands.
- **Governance:** All new metrics belong in `backend/dusense/semantic/models/*.yaml` (never duplicated raw SQL in route handlers). Never call sales-order totals "revenue".

## Local Checks Before Opening a PR
```bash
cd backend
uv sync --dev
uv run pytest -v
uv run ruff check dusense tests
uv run pyright dusense

cd ../frontend
bun install
bun run build
```

See [docs/16-contributing-and-governance.md](./docs/16-contributing-and-governance.md) for architecture, connector plugin, and doc-gate guidelines.
