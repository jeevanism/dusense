"""Pluggable SourceConnector implementations."""

from dusense.etl.connectors.base import SourceConnector
from dusense.etl.connectors.pg_backup_clone import PgBackupCloneConnector
from dusense.etl.connectors.pg_direct import PgDirectConnector
from dusense.etl.connectors.pg_replica import PgReplicaConnector

__all__ = [
    "PgBackupCloneConnector",
    "PgDirectConnector",
    "PgReplicaConnector",
    "SourceConnector",
]
