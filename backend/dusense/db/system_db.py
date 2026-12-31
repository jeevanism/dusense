"""SQLAlchemy 2 ORM models for dusense_system (PostgreSQL application state DB)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Engine,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    select,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from dusense.core.config import get_settings
from dusense.core.security import STARTER_ROLES, hash_password


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    permissions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    users: Mapped[list[User]] = relationship(back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Deny-by-default: empty list [] denies all rows; NULL grants unrestricted scope.
    allowed_company_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True, default=list)
    allowed_sales_team_ids: Mapped[list[int] | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    allowed_warehouse_ids: Mapped[list[int] | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    role: Mapped[Role] = relationship(back_populates="users")


class SyncJob(Base):
    __tablename__ = "sync_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    profile: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    snapshot_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rows_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TableSyncState(Base):
    __tablename__ = "table_sync_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    table_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    last_watermark: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="idle")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class SavedWidget(Base):
    """Declarative JSON widget specs pinned by users (never raw SQL or executable JS)."""

    __tablename__ = "saved_widgets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    chart_type: Mapped[str] = mapped_column(String(24), nullable=False, default="bar")
    spec_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class AiChatLog(Base):
    """Audit trail of AI prompts, parsed governed specs, and compiled DuckDB SQL."""

    __tablename__ = "ai_chat_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    spec_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    compiled_sql: Mapped[str | None] = mapped_column(Text, nullable=True)
    snapshot_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    execution_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ok")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


class ScheduledDigest(Base):
    """Scheduled SMTP email or Slack webhook KPI digest pinned to owner's RBAC/RLS."""

    __tablename__ = "scheduled_digests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    vertical: Mapped[str] = mapped_column(String(24), nullable=False, default="sales")
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="email")
    recipient: Mapped[str] = mapped_column(String(512), nullable=False)
    cron_expr: Mapped[str] = mapped_column(String(64), nullable=False, default="0 8 * * 1")
    reporting_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )


@lru_cache(maxsize=4)
def build_engine(database_url: str) -> Engine:
    kwargs: dict[str, Any] = {"pool_pre_ping": True, "future": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(database_url, **kwargs)


@lru_cache(maxsize=4)
def build_session_factory(database_url: str) -> sessionmaker[Session]:
    return sessionmaker(bind=build_engine(database_url), autoflush=False, expire_on_commit=False)


def get_db_session() -> Iterator[Session]:
    settings = get_settings()
    factory = build_session_factory(settings.system_db_url)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def init_system_db(database_url: str) -> None:
    Base.metadata.create_all(bind=build_engine(database_url))


def seed_defaults(session: Session, admin_email: str, admin_password: str) -> dict[str, str]:
    """Idempotently seed starter RBAC roles and bootstrap Admin user."""
    created: dict[str, str] = {}
    role_map: dict[str, Role] = {}
    for role_name, (desc, perms) in STARTER_ROLES.items():
        role = session.scalar(select(Role).where(Role.name == role_name))
        if role is None:
            role = Role(name=role_name, description=desc, permissions=perms)
            session.add(role)
            session.flush()
            created[f"role:{role_name}"] = "created"
        role_map[role_name] = role

    admin = session.scalar(select(User).where(User.email == admin_email.lower()))
    if admin is None:
        admin = User(
            email=admin_email.lower(),
            full_name="DuSense Administrator",
            password_hash=hash_password(admin_password),
            role_id=role_map["Admin"].id,
            is_active=True,
            # Admin explicitly receives unrestricted scope (None)
            allowed_company_ids=None,
            allowed_sales_team_ids=None,
            allowed_warehouse_ids=None,
        )
        session.add(admin)
        created[f"user:{admin_email.lower()}"] = "created"

    session.commit()
    return created


def record_audit(
    session: Session,
    user_id: int | None,
    action: str,
    resource: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            user_id=user_id,
            action=action,
            resource=resource,
            details=details or {},
        )
    )
    session.commit()
