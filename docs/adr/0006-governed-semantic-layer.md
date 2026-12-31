# ADR 0006 — One Governed Semantic Layer

- **Status:** Accepted (Release `0.2`)
- **Decision:** Define all business metrics, grains, currency policies, owners, versions, and required permissions in versioned YAML models (`dusense/semantic/models/*.yaml`), compiled through one parameterized SQL compiler (`compiler.py`) with unconditional server-side RLS injection.
- **Rationale:** Eliminates metric drift between dashboards, stories, DataGrids, exports, digests, and the future `0.4` AI chatbot; enforces financial naming accuracy (`confirmed_order_value` vs. `invoiced_sales` vs. `recognised_revenue`).
- **Trade-offs:** Adding a new KPI requires declaring it in the YAML model instead of ad-hoc SQL in a route handler.
