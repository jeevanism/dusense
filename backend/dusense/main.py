"""FastAPI entrypoint for DuSense Release 0.2 — Sales Analytics MVP."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from dusense import __version__
from dusense.api.v1 import (
    ai,
    auth,
    dashboards,
    datagrid,
    digests,
    exports,
    manufacturing,
    sales,
    system,
)
from dusense.core.config import get_settings
from dusense.core.logging import configure_logging
from dusense.db.system_db import build_session_factory, init_system_db, seed_defaults
from dusense.etl.publisher import get_active_snapshot_manifest

logger = logging.getLogger(__name__)
settings = get_settings()
configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if settings.demo_auto_seed:
        if not settings.admin_email or not settings.admin_password or not settings.secret_key:
            raise RuntimeError(
                "DUSENSE_DEMO_AUTO_SEED=true requires DUSENSE_SECRET_KEY, "
                "DUSENSE_ADMIN_EMAIL, and DUSENSE_ADMIN_PASSWORD in your environment/.env."
            )
        try:
            init_system_db(settings.system_db_url)
            factory = build_session_factory(settings.system_db_url)
            with factory() as session:
                created = seed_defaults(session, settings.admin_email, settings.admin_password)
                if created:
                    logger.info("Seeded system defaults: %s", created)
        except Exception as exc:  # pragma: no cover - graceful when DB isn't booted yet
            logger.warning("Skipping auto-seed (system DB unreachable): %s", exc)
    yield


app = FastAPI(
    title="DuSense API",
    description="Open-source self-hosted BI & analytics platform for Odoo 20 Community Edition.",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(sales.router)
app.include_router(manufacturing.router)
app.include_router(datagrid.router)
app.include_router(exports.router)
app.include_router(ai.router)
app.include_router(dashboards.router)
app.include_router(digests.router)
app.include_router(system.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, object]:
    """Liveness endpoint (independent of Odoo availability)."""
    manifest = get_active_snapshot_manifest(settings.source_root)
    return {
        "status": "ok",
        "service": "dusense-api",
        "version": __version__,
        "odoo_target": "20.0-community",
        "snapshot_ready": manifest is not None,
        "active_snapshot_id": manifest["snapshot_id"] if manifest else None,
    }
