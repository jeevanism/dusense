"""Profile C — Direct off-peak read-only PostgreSQL connector (small/medium DBs)."""

from __future__ import annotations

from typing import Any

import psycopg

from dusense.etl.connectors.base import SourceConnector, SourceGuardrails
from dusense.odoo.capabilities import CompatibilityReport
from dusense.odoo.schema_inspector import inspect_live_postgres


class PgDirectConnector(SourceConnector):
    profile = "pg_direct"
    consistency_guarantee = "eventually_consistent"

    def __init__(self, dsn: str, guardrails: SourceGuardrails | None = None) -> None:
        self._dsn = dsn
        self._guardrails = guardrails or SourceGuardrails()

    def connect(self) -> psycopg.Connection[Any]:
        conn = psycopg.connect(
            self._dsn,
            autocommit=False,
            options=(
                f"-c default_transaction_read_only=on "
                f"-c statement_timeout={self._guardrails.statement_timeout_s * 1000} "
                f"-c lock_timeout={self._guardrails.lock_timeout_s * 1000}"
            ),
        )
        return conn

    def inspect(self) -> CompatibilityReport:
        with self.connect() as conn:
            return inspect_live_postgres(conn)
