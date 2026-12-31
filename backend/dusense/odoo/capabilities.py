"""Odoo 20 Community capability flags computed from schema inspection."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TableSpec:
    name: str
    group: str
    sync_mode: str
    required_module: str
    pk: list[str]
    watermark: str | None
    columns: list[str]
    optional_columns: list[str] = field(default_factory=list)
    jsonb_columns: list[str] = field(default_factory=list)
    partition_col: str | None = None


@dataclass(frozen=True)
class CompatibilityReport:
    odoo_version: str
    edition: str
    compatible: bool
    installed_modules: list[str]
    missing_tables: dict[str, list[str]]
    missing_required_columns: dict[str, list[str]]
    available_optional_columns: dict[str, list[str]]
    forbidden_tables_present: list[str]
    features: dict[str, bool]
    notes: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "odoo_version": self.odoo_version,
            "edition": self.edition,
            "compatible": self.compatible,
            "installed_modules": self.installed_modules,
            "missing_tables": self.missing_tables,
            "missing_required_columns": self.missing_required_columns,
            "available_optional_columns": self.available_optional_columns,
            "forbidden_tables_present": self.forbidden_tables_present,
            "features": self.features,
            "notes": self.notes,
        }
