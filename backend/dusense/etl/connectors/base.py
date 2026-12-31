"""Abstract connector contract (Phase 1 Odoo 20 Community PostgreSQL; pluggable for custom connectors)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from dusense.odoo.capabilities import CompatibilityReport


@dataclass(frozen=True)
class SourceGuardrails:
    max_connections: int = 2
    batch_size: int = 50_000
    statement_timeout_s: int = 120
    lock_timeout_s: int = 5
    max_window_min: int = 120
    overlap_minutes: int = 15


class SourceConnector(ABC):
    """Contract all Odoo 20 Community source connectors implement."""

    profile: str
    consistency_guarantee: str

    @abstractmethod
    def connect(self) -> Any:
        """Open a bounded, read-only connection to the source."""

    @abstractmethod
    def inspect(self) -> CompatibilityReport:
        """Verify Odoo 20 Community schema compatibility."""
