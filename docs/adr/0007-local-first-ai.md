# ADR 0007 — Local-First, Governed AI (Structured Specs, Never Raw SQL)

- **Status:** Accepted (Release `0.4`)
- **Decision:** Keep AI **optional** and **local-first** (`disabled`, `ollama`, or company-approved `openai_compatible` gateway). Require the LLM to emit a strict Pydantic `WidgetQuerySpec` JSON object (`extra="forbid"`) over the requesting user's **permission-filtered semantic catalog**, compiled through the same RLS-enforcing DuckDB SQL compilers used by dashboards.
- **Rationale:** Raw Text-to-SQL over ERP schemas causes silent wrong numbers and RBAC bypass risks. Local/approved endpoints respect confidential financial and manufacturing data. Grounded deterministic summaries prevent hallucinated figures.
- **Trade-offs:** AI can only query governed metrics/dimensions declared in `semantic/models/*.yaml`; adding a new AI-queryable KPI requires defining it once in YAML.
