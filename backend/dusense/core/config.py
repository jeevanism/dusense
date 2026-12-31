"""Typed DUSENSE_* application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SourceProfile = Literal["pg_replica", "pg_backup_clone", "pg_direct"]
LLMProvider = Literal["disabled", "ollama", "openai_compatible"]


class Settings(BaseSettings):
    """Runtime settings loaded strictly from DUSENSE_* environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="DUSENSE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    log_level: str = "INFO"
    data_dir: Path = Path("./data")
    source_name: str = "odoo-main"
    preferred_lang: str = "en_US"

    # Application state DB (PostgreSQL: dusense_system)
    system_db_host: str = "localhost"
    system_db_port: int = 5432
    system_db_name: str = "dusense_system"
    system_db_user: str = "dusense"
    system_db_password: str = ""
    system_db_url_override: str = ""
    secret_key: str = ""

    # Standalone Auth / JWT / Bootstrap Admin (set via .env / environment variables)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 30
    refresh_token_ttl_days: int = 7
    cookie_secure: bool = False
    admin_email: str = ""
    admin_password: str = ""
    demo_auto_seed: bool = False
    login_rate_limit_per_min: int = 10

    # Odoo 20 Community source DB (Phase 1 — read-only)
    source_profile: SourceProfile = "pg_replica"
    source_host: str = ""
    source_port: int = 5432
    source_db_name: str = "odoo"
    source_db_user: str = "dusense_ro"
    source_db_password: str = ""

    # Source protection guardrails
    source_max_connections: int = Field(default=2, ge=1, le=8)
    source_batch_size: int = Field(default=50_000, ge=100, le=500_000)
    source_statement_timeout_s: int = Field(default=120, ge=5, le=1800)
    source_lock_timeout_s: int = Field(default=5, ge=1, le=60)
    source_max_window_min: int = Field(default=120, ge=5, le=720)
    sync_overlap_minutes: int = Field(default=15, ge=0, le=240)
    sync_schedule_cron: str = "0 2 * * *"
    snapshot_retention: int = Field(default=3, ge=1, le=30)

    # DuckDB serving sandbox & resource budgets
    query_max_concurrency: int = Field(default=4, ge=1, le=64)
    query_threads: int = Field(default=4, ge=1, le=64)
    query_memory_limit: str = "2GB"
    query_timeout_seconds: int = Field(default=10, ge=1, le=300)
    datagrid_timeout_seconds: int = Field(default=30, ge=1, le=300)

    # AI / LLM policy (0.4 — disabled by default)
    llm_provider: LLMProvider = "disabled"
    llm_base_url: str = "http://ollama:11434"
    llm_model: str = ""
    llm_api_key: str = ""

    # Scheduled digest delivery (0.5 — SMTP email & Slack webhook)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "dusense@localhost"
    smtp_use_tls: bool = True

    # Web
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    @property
    def source_root(self) -> Path:
        return self.data_dir / "sources" / self.source_name

    @property
    def bronze_dir(self) -> Path:
        return self.source_root / "bronze"

    @property
    def snapshots_dir(self) -> Path:
        return self.source_root / "snapshots"

    @property
    def active_pointer_path(self) -> Path:
        return self.source_root / "active.json"

    @property
    def staging_dir(self) -> Path:
        return self.data_dir / "staging"

    @property
    def temp_dir(self) -> Path:
        return self.data_dir / "temp"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def leases_dir(self) -> Path:
        return self.source_root / "leases"

    @property
    def source_dsn(self) -> str:
        return (
            f"host={self.source_host} port={self.source_port} "
            f"dbname={self.source_db_name} user={self.source_db_user} "
            f"password={self.source_db_password}"
        )

    @property
    def system_db_url(self) -> str:
        if self.system_db_url_override:
            return self.system_db_url_override
        return (
            f"postgresql+psycopg://{self.system_db_user}:{self.system_db_password}"
            f"@{self.system_db_host}:{self.system_db_port}/{self.system_db_name}"
        )

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> Settings:
        if self.env.lower() == "production":
            if len(self.secret_key) < 32:
                raise ValueError(
                    "DUSENSE_SECRET_KEY must be at least 32 characters in production "
                    "(generate with: openssl rand -hex 32)."
                )
            if not self.system_db_url_override and not self.system_db_password:
                raise ValueError("DUSENSE_SYSTEM_DB_PASSWORD must be set in production.")
            if self.demo_auto_seed and (not self.admin_email or not self.admin_password):
                raise ValueError(
                    "DUSENSE_ADMIN_EMAIL and DUSENSE_ADMIN_PASSWORD must be set when "
                    "DUSENSE_DEMO_AUTO_SEED=true in production."
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
