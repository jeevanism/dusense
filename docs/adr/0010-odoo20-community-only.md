# ADR 0010 — Exclusively Target Odoo 20 Community Edition

- **Status:** Accepted (Release `0.1`)
- **Decision:** DuSense exclusively targets **Odoo 20 Community Edition**. No backward compatibility with Odoo 16–19 and no dependency on Enterprise-exclusive modules.
- **Rationale:** Odoo 19/20 removed `stock_valuation_layer`, `stock_scrap`, `uom_category`, `ir_property`, and `ir_translation`, and renamed UoM keys unevenly (`sale_order_line.product_uom_id` vs. `stock_move.uom_id`). Supporting older versions inside v1 multiplies schema branches and bug surface area.
- **Trade-offs:** Teams on Odoo 16–19 cannot use DuSense `0.1–1.0` directly without adding a new version adapter under `dusense/odoo/versions/`.
