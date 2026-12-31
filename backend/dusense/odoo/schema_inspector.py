"""Runtime & offline Odoo 20 Community schema inspector."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from dusense.odoo.capabilities import CompatibilityReport, TableSpec

MAPPINGS_PATH = Path(__file__).parent / "versions" / "v20" / "mappings.yaml"


def load_v20_mappings(path: Path = MAPPINGS_PATH) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_table_specs(path: Path = MAPPINGS_PATH) -> dict[str, TableSpec]:
    raw = load_v20_mappings(path)
    specs: dict[str, TableSpec] = {}
    for name, cfg in raw["tables"].items():
        specs[name] = TableSpec(
            name=name,
            group=cfg["group"],
            sync_mode=cfg["sync_mode"],
            required_module=cfg["required_module"],
            pk=list(cfg["pk"]),
            watermark=cfg.get("watermark"),
            columns=list(cfg["columns"]),
            optional_columns=list(cfg.get("optional_columns", [])),
            jsonb_columns=list(cfg.get("jsonb_columns", [])),
            partition_col=cfg.get("partition_col"),
        )
    return specs


def parse_pg_dump_schema(sql_path: Path) -> dict[str, dict[str, str]]:
    """Parse CREATE TABLE public.<table> blocks from a pg_dump SQL schema file."""
    text = sql_path.read_text(encoding="utf-8", errors="replace")
    tables: dict[str, dict[str, str]] = {}
    pattern = re.compile(r"CREATE TABLE public\.(\w+) \((.*?)\n\);", re.S)
    for match in pattern.finditer(text):
        table_name = match.group(1)
        cols: dict[str, str] = {}
        for raw_line in match.group(2).splitlines():
            line = raw_line.strip().rstrip(",")
            if not line or line.startswith(
                ("CONSTRAINT ", "UNIQUE ", "PRIMARY ", "CHECK ", "FOREIGN ")
            ):
                continue
            parts = line.split(None, 1)
            if len(parts) == 2:
                col_name = parts[0].strip('"')
                cols[col_name] = parts[1]
        tables[table_name] = cols
    return tables


def inspect_schema_dict(
    schema_tables: dict[str, dict[str, str]],
    installed_modules: list[str] | None = None,
    mappings_path: Path = MAPPINGS_PATH,
) -> CompatibilityReport:
    """Validate an introspected table->col map against Odoo 20 Community specs."""
    raw = load_v20_mappings(mappings_path)
    specs = load_table_specs(mappings_path)
    forbidden_tables = list(raw.get("forbidden_tables", []))

    missing_tables: dict[str, list[str]] = {}
    missing_required_columns: dict[str, list[str]] = {}
    available_optional_columns: dict[str, list[str]] = {}

    for tname, spec in specs.items():
        if tname not in schema_tables:
            missing_tables.setdefault(spec.required_module, []).append(tname)
            continue
        present = schema_tables[tname]
        req_missing = [c for c in spec.columns if c not in present]
        if req_missing:
            missing_required_columns[tname] = req_missing
        opt_present = [c for c in spec.optional_columns if c in present]
        if opt_present:
            available_optional_columns[tname] = opt_present

    legacy_present = [t for t in forbidden_tables if t in schema_tables]

    sales_ok = (
        "sale_order" not in missing_tables.get("sale", [])
        and "sale_order_line" not in missing_tables.get("sale", [])
        and "sale_order" not in missing_required_columns
        and "sale_order_line" not in missing_required_columns
    )
    mrp_ok = (
        "mrp_production" not in missing_tables.get("mrp", [])
        and "mrp_workorder" not in missing_tables.get("mrp", [])
        and "mrp_production" not in missing_required_columns
        and "mrp_workorder" not in missing_required_columns
    )
    stock_ok = "stock_move" in schema_tables and "stock_move" not in missing_required_columns
    sale_margin_ok = "margin" in available_optional_columns.get(
        "sale_order_line", []
    ) and "purchase_price" in available_optional_columns.get("sale_order_line", [])
    mo_sale_link = "sale_line_id" in available_optional_columns.get("mrp_production", [])

    features = {
        "sales_core": sales_ok,
        "sales_margin": sale_margin_ok,
        "mrp_core": mrp_ok and stock_ok,
        "mrp_scrap_on_stock_move": stock_ok and "is_scrap" in schema_tables.get("stock_move", {}),
        "mrp_sale_traceability": mrp_ok and mo_sale_link,
        "multi_currency": "res_currency_rate" in schema_tables
        and "res_currency_rate" not in missing_required_columns,
        "uom_relative_chain": "uom_uom" in schema_tables
        and "relative_uom_id" in schema_tables.get("uom_uom", {})
        and "relative_factor" in schema_tables.get("uom_uom", {}),
    }

    notes: list[str] = []
    if legacy_present:
        notes.append(
            f"Legacy pre-Odoo-20 tables detected ({', '.join(legacy_present)}). "
            "DuSense exclusively targets Odoo 20 Community Edition."
        )
    if not sale_margin_ok:
        notes.append("Optional sale_margin fields not found; margin KPIs will be disabled.")
    if missing_required_columns:
        notes.append(f"Missing required columns in: {', '.join(missing_required_columns)}.")

    compatible = (
        sales_ok and mrp_ok and stock_ok and not legacy_present and not missing_required_columns
    )
    return CompatibilityReport(
        odoo_version="20.0",
        edition="community",
        compatible=compatible,
        installed_modules=sorted(installed_modules or []),
        missing_tables=missing_tables,
        missing_required_columns=missing_required_columns,
        available_optional_columns=available_optional_columns,
        forbidden_tables_present=legacy_present,
        features=features,
        notes=notes,
    )


def inspect_pg_dump(sql_path: Path) -> CompatibilityReport:
    """Offline compatibility check against a pg_dump schema file."""
    return inspect_schema_dict(parse_pg_dump_schema(sql_path))


def inspect_live_postgres(conn: Any) -> CompatibilityReport:
    """Live compatibility check via information_schema using a psycopg connection."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position
            """
        )
        schema_tables: dict[str, dict[str, str]] = {}
        for tname, cname, dtype in cur.fetchall():
            schema_tables.setdefault(tname, {})[cname] = dtype

        installed_modules: list[str] = []
        if "ir_module_module" in schema_tables:
            cur.execute("SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name")
            installed_modules = [row[0] for row in cur.fetchall()]

    return inspect_schema_dict(schema_tables, installed_modules=installed_modules)
