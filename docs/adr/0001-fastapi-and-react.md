# ADR 0001 — FastAPI + React (TypeScript) Stack

- **Status:** Accepted (Release `0.2`)
- **Decision:** Build the API layer with **Python + FastAPI** (managed with **`uv`**) and the interactive UI with **React 19 + TypeScript + Vite + TanStack Query + TanStack Table + Apache ECharts** (managed with **`bun`**).
- **Rationale:** FastAPI unifies ETL, DuckDB, semantic compilation, and future AI orchestration in one typed Python ecosystem; React + TanStack + ECharts delivers stateful cross-filtering, virtualized server-side DataGrids, and crisp BI charts without server-rendered page reloads.
- **Trade-offs:** Separate frontend/backend build pipelines, mitigated by shared OpenAPI contracts and fast `uv` + `bun` tooling.
