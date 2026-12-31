"""Validate Odoo 20 Community mappings.yaml against the real reference dump."""

from pathlib import Path

import pytest

from dusense.odoo.schema_inspector import (
    inspect_pg_dump,
    inspect_schema_dict,
    load_table_specs,
    load_v20_mappings,
)

REFERENCE_DUMP = Path(__file__).resolve().parents[2] / "odoo-20" / "odoo_schema.sql"


def test_no_forbidden_columns_in_allow_lists() -> None:
    raw = load_v20_mappings()
    forbidden = set(raw["forbidden_columns"])
    for tname, cfg in raw["tables"].items():
        all_cols = set(cfg["columns"]) | set(cfg.get("optional_columns", []))
        leaked = forbidden & all_cols
        assert not leaked, f"Forbidden column(s) {leaked} found in {tname}"


def test_no_forbidden_legacy_tables_in_allow_lists() -> None:
    raw = load_v20_mappings()
    forbidden_tables = set(raw["forbidden_tables"])
    specs = load_table_specs()
    overlap = forbidden_tables & set(specs.keys())
    assert not overlap, f"Legacy pre-Odoo-20 tables in mappings: {overlap}"


def test_legacy_table_fails_compatibility_check() -> None:
    report = inspect_schema_dict({"stock_valuation_layer": {"id": "integer"}})
    assert not report.compatible
    assert "stock_valuation_layer" in report.forbidden_tables_present


@pytest.mark.skipif(not REFERENCE_DUMP.exists(), reason="Local odoo_schema.sql dump not present")
def test_real_odoo20_community_dump_is_compatible() -> None:
    report = inspect_pg_dump(REFERENCE_DUMP)
    assert report.compatible, f"Incompatible: {report.to_dict()}"
    assert report.missing_tables == {}
    assert report.missing_required_columns == {}
    assert report.forbidden_tables_present == []
    assert report.features["sales_core"] is True
    assert report.features["sales_margin"] is True
    assert report.features["mrp_core"] is True
    assert report.features["mrp_scrap_on_stock_move"] is True
    assert report.features["mrp_sale_traceability"] is True
    assert report.features["multi_currency"] is True
    assert report.features["uom_relative_chain"] is True
