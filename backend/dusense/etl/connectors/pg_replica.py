"""Profile A — PostgreSQL streaming read replica connector (recommended production default)."""

from __future__ import annotations

from typing import Any

import psycopg

from dusense.etl.connectors.pg_direct import PgDirectConnector


class PgReplicaConnector(PgDirectConnector):
    profile = "pg_replica"
    consistency_guarantee = "snapshot_consistent_when_feasible"

    def get_replication_lag_seconds(self, conn: psycopg.Connection[Any]) -> float | None:
        """Query replica replay lag if running against a streaming standby."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT CASE
                    WHEN pg_is_in_recovery() THEN
                        EXTRACT(EPOCH FROM (now() - pg_last_xact_replay_timestamp()))
                    ELSE NULL
                END
                """
            )
            row = cur.fetchone()
            return float(row[0]) if row and row[0] is not None else None
