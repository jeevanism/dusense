"""Profile B — Ephemeral PostgreSQL backup/snapshot clone connector (maximum isolation)."""

from __future__ import annotations

from dusense.etl.connectors.pg_direct import PgDirectConnector


class PgBackupCloneConnector(PgDirectConnector):
    """Connects to an isolated clone restored from an RDS/EBS snapshot or pg_basebackup."""

    profile = "pg_backup_clone"
    consistency_guarantee = "exact_point_in_time"
