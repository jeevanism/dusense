"""DuSense worker & CLI entrypoint (Release 0.1)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from dusense.core.config import get_settings
from dusense.core.logging import configure_logging
from dusense.db.system_db import build_session_factory, init_system_db, seed_defaults
from dusense.etl.benchmark import run_benchmark
from dusense.etl.marts import build_marts_duckdb
from dusense.etl.publisher import (
    generate_snapshot_id,
    get_active_snapshot,
    publish_snapshot,
    rollback_snapshot,
)
from dusense.etl.sync import run_sync
from dusense.etl.synthetic import generate_synthetic_bronze
from dusense.odoo.schema_inspector import inspect_pg_dump

logger = logging.getLogger(__name__)


def cmd_synthetic(sales_lines: int, mrp_orders: int | None, seed: int) -> None:
    settings = get_settings()
    logger.info("Generating synthetic Odoo 20 Community dataset (%d sales lines)...", sales_lines)
    generate_synthetic_bronze(
        settings.bronze_dir, sales_lines=sales_lines, mrp_orders=mrp_orders, seed=seed
    )
    cmd_build(source_profile="synthetic")


def cmd_build(source_profile: str = "manual") -> None:
    settings = get_settings()
    snap_id = generate_snapshot_id()
    staging_dir = settings.staging_dir / snap_id
    marts_path = staging_dir / "marts.duckdb"
    row_counts = build_marts_duckdb(
        bronze_dir=settings.bronze_dir,
        output_duckdb_path=marts_path,
        preferred_lang=settings.preferred_lang,
        temp_dir=settings.temp_dir,
    )
    manifest = publish_snapshot(
        source_root=settings.source_root,
        staging_snapshot_dir=staging_dir,
        snapshot_id=snap_id,
        row_counts=row_counts,
        source_profile=source_profile,
        retention=settings.snapshot_retention,
    )
    print(json.dumps(manifest, indent=2))


def cmd_benchmark(threads: int | None) -> None:
    settings = get_settings()
    active = get_active_snapshot(settings.source_root)
    if not active:
        raise SystemExit("No active snapshot found. Run `synthetic` first.")
    marts_path = settings.source_root / active["marts_path"]
    report = run_benchmark(
        bronze_dir=settings.bronze_dir,
        marts_path=marts_path,
        threads=threads or settings.query_threads,
    )
    print(json.dumps(report, indent=2))


def cmd_inspect_dump(sql_path: Path) -> None:
    report = inspect_pg_dump(sql_path)
    print(json.dumps(report.to_dict(), indent=2))
    if not report.compatible:
        sys.exit(1)


def cmd_rollback(snapshot_id: str) -> None:
    settings = get_settings()
    manifest = rollback_snapshot(settings.source_root, snapshot_id)
    print(json.dumps(manifest, indent=2))


def cmd_sync(full_refresh: bool, reconcile: bool) -> None:
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    session = None
    if settings.system_db_url_override or settings.system_db_host:
        try:
            init_system_db(settings.system_db_url)
            factory = build_session_factory(settings.system_db_url)
            session = factory()
        except Exception as exc:
            logger.warning("Running sync without system DB job tracking: %s", exc)
    try:
        result = run_sync(
            settings,
            session=session,
            full_refresh=full_refresh,
            reconcile_deletes=reconcile,
        )
        print(json.dumps(result, indent=2))
    finally:
        if session is not None:
            session.close()


def cmd_init_db() -> None:
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        raise SystemExit(
            "Set DUSENSE_ADMIN_EMAIL and DUSENSE_ADMIN_PASSWORD in your .env "
            "before running `init-db`."
        )
    if not settings.secret_key:
        raise SystemExit(
            "Set DUSENSE_SECRET_KEY in your .env (generate with: openssl rand -hex 32)."
        )
    init_system_db(settings.system_db_url)
    factory = build_session_factory(settings.system_db_url)
    with factory() as session:
        created = seed_defaults(session, settings.admin_email, settings.admin_password)
    print(json.dumps({"status": "ok", "created": created}, indent=2))


def _run_due_digests() -> None:
    """Deliver active scheduled digests strictly under each owner's RBAC/RLS."""
    from datetime import UTC, datetime

    from apscheduler.triggers.cron import CronTrigger
    from sqlalchemy import select

    from dusense.core.security import Principal
    from dusense.db.duckdb_engine import DuckDBQueryEngine
    from dusense.db.system_db import ScheduledDigest, User
    from dusense.notifications.digests import (
        render_digest_summary,
        send_slack_digest,
        send_smtp_digest,
    )

    settings = get_settings()
    factory = build_session_factory(settings.system_db_url)
    engine = DuckDBQueryEngine(settings)
    now = datetime.now(UTC)

    with factory() as session:
        digests = session.scalars(
            select(ScheduledDigest).where(ScheduledDigest.is_active.is_(True))
        ).all()
        for d in digests:
            try:
                trigger = CronTrigger.from_crontab(d.cron_expr, timezone=UTC)
                prev = d.last_sent_at or d.created_at
                nxt = trigger.get_next_fire_time(None, prev)
                if nxt is None or nxt > now:
                    continue
                owner = session.get(User, d.user_id)
                if owner is None or not owner.is_active:
                    continue
                principal = Principal(
                    user_id=owner.id,
                    email=owner.email,
                    full_name=owner.full_name,
                    role_name=owner.role.name,
                    permissions=frozenset(owner.role.permissions or []),
                    allowed_company_ids=tuple(owner.allowed_company_ids)
                    if owner.allowed_company_ids is not None
                    else None,
                    allowed_sales_team_ids=tuple(owner.allowed_sales_team_ids)
                    if owner.allowed_sales_team_ids is not None
                    else None,
                )
                rendered = render_digest_summary(
                    d.vertical, principal, engine, d.reporting_currency
                )
                if d.channel == "email":
                    send_smtp_digest(settings, d.recipient, d.name, rendered["text"])
                else:
                    send_slack_digest(d.recipient, d.name, rendered["text"])
                d.last_status = "sent"
            except Exception as exc:
                logger.warning("Scheduled digest %s failed: %s", d.id, exc)
                d.last_status = "failed"
            d.last_sent_at = now
            session.commit()


def cmd_serve() -> None:
    """Run background APScheduler loop for scheduled digests."""
    import time

    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler()
    scheduler.add_job(_run_due_digests, "interval", minutes=5, id="dusense_digests")
    scheduler.start()
    logger.info("dusense-worker started with APScheduler digest runner.")
    try:
        while True:
            time.sleep(60)
    finally:
        scheduler.shutdown(wait=False)


def main(argv: list[str] | None = None) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    parser = argparse.ArgumentParser(prog="dusense.worker", description="DuSense ETL Worker CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_syn = sub.add_parser("synthetic", help="Generate Odoo 20 synthetic Bronze data & publish")
    p_syn.add_argument("--sales-lines", type=int, default=1_000_000)
    p_syn.add_argument("--mrp-orders", type=int, default=None)
    p_syn.add_argument("--seed", type=int, default=42)

    sub.add_parser("build", help="Rebuild marts.duckdb from Bronze Parquet and atomically publish")

    p_bench = sub.add_parser("benchmark", help="Run reproducible DuckDB/Parquet benchmarks")
    p_bench.add_argument("--threads", type=int, default=None)

    p_insp = sub.add_parser("inspect-dump", help="Validate an Odoo 20 pg_dump SQL schema file")
    p_insp.add_argument("sql_path", type=Path)

    p_rb = sub.add_parser("rollback", help="Roll active.json back to a retained snapshot ID")
    p_rb.add_argument("snapshot_id", type=str)

    p_sync = sub.add_parser("sync", help="Run controlled read-only Odoo 20 Community sync")
    p_sync.add_argument("--full", action="store_true", help="Force full table refresh")
    p_sync.add_argument(
        "--reconcile", action="store_true", help="Run hard-delete ID reconciliation"
    )
    sub.add_parser("init-db", help="Initialize dusense_system tables and seed roles/admin user")
    sub.add_parser("serve", help="Run background worker process")

    args = parser.parse_args(argv)
    if args.command == "synthetic":
        cmd_synthetic(args.sales_lines, args.mrp_orders, args.seed)
    elif args.command == "build":
        cmd_build()
    elif args.command == "benchmark":
        cmd_benchmark(args.threads)
    elif args.command == "inspect-dump":
        cmd_inspect_dump(args.sql_path)
    elif args.command == "rollback":
        cmd_rollback(args.snapshot_id)
    elif args.command == "sync":
        cmd_sync(args.full, args.reconcile)
    elif args.command == "init-db":
        cmd_init_db()
    elif args.command == "serve":
        cmd_serve()


if __name__ == "__main__":
    main()
