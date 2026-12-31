"""Sandboxed read-only DuckDB query runner with snapshot pinning & timeout watchdog."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any

import duckdb

from dusense.core.config import Settings
from dusense.etl.publisher import get_active_snapshot, snapshot_lease


class QueryPoolBusyError(RuntimeError):
    """Raised when the bounded DuckDB execution pool cannot admit a request in time."""


class DuckDBQueryEngine:
    """Bounded, read-only DuckDB engine locked to self-contained marts.duckdb snapshots."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._semaphore = threading.BoundedSemaphore(settings.query_max_concurrency)

    def resolve_active_snapshot_id(self) -> str | None:
        active = get_active_snapshot(self._settings.source_root)
        return str(active["snapshot_id"]) if active else None

    def execute(
        self,
        sql: str,
        params: Sequence[Any] | None = None,
        snapshot_id: str | None = None,
        timeout_seconds: int | None = None,
        acquire_timeout_s: float = 2.0,
    ) -> tuple[str, list[str], list[tuple[Any, ...]]]:
        """Run a parameterized read-only query against a pinned, leased snapshot."""
        resolved_id = snapshot_id or self.resolve_active_snapshot_id()
        if not resolved_id:
            raise FileNotFoundError("No active DuSense analytical snapshot published yet.")

        if not self._semaphore.acquire(timeout=acquire_timeout_s):
            raise QueryPoolBusyError("Analytical query pool is busy; please retry shortly.")

        timeout = timeout_seconds or self._settings.query_timeout_seconds
        try:
            with snapshot_lease(self._settings.source_root, resolved_id) as marts_path:
                if not marts_path.exists():
                    raise FileNotFoundError(f"Snapshot {resolved_id} marts.duckdb missing.")
                con = duckdb.connect(str(marts_path), read_only=True)
                timer: threading.Timer | None = None
                try:
                    con.execute(f"SET threads = {self._settings.query_threads}")
                    con.execute(f"SET memory_limit = '{self._settings.query_memory_limit}'")
                    self._settings.temp_dir.mkdir(parents=True, exist_ok=True)
                    con.execute(f"SET temp_directory = '{self._settings.temp_dir.as_posix()}'")
                    con.execute("SET enable_external_access = false")
                    con.execute("SET lock_configuration = true")

                    timer = threading.Timer(timeout, con.interrupt)
                    timer.start()
                    cur = con.execute(sql, list(params) if params else [])
                    cols = [desc[0] for desc in cur.description or []]
                    rows = cur.fetchall()
                    return resolved_id, cols, rows
                finally:
                    if timer:
                        timer.cancel()
                    con.close()
        finally:
            self._semaphore.release()
