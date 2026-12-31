# 16 — Contributing & Governance

## License
DuSense is licensed under the **MIT License** ([LICENSE](../LICENSE)).

## Extension Points

### 1. Adding a New Metric
1. Declare the metric in `backend/dusense/semantic/models/sales.yaml` or `manufacturing.yaml` with `version`, `owner`, `grain`, `description`, `format`, `required_permission`, and `allowed_dimensions`.
2. Verify financial naming accuracy (`confirmed_order_value` vs. `delivered_value` vs. `invoiced_sales` vs. `recognised_revenue`).
3. Add a unit test verifying permission gating and RLS isolation.

### 2. Adding a New Odoo Source Connector
1. Subclass `SourceConnector` in `backend/dusense/etl/connectors/`.
2. Output allow-listed columns matching `backend/dusense/odoo/versions/v20/mappings.yaml`.
3. Write Bronze ZSTD Parquet via `bronze.py` so `marts.duckdb` building, atomic publishing, and the entire API/UI remain unchanged.

### 3. Documentation Release Gate
Every PR introducing a new endpoint, table, security boundary, or architectural choice updates the corresponding doc (and root `llms.txt` if structure, scope, or key entry points change) and ticks [07-docs-checklist.md](./07-docs-checklist.md).

## Security Reporting
Do not open public issues with credentials, real company dumps, or live vulnerability details. Remove any local database exports (`odoo-20/`, `*.dump`, `data/`) before committing.
