"""Verify no hardcoded credentials remain and production enforces required secrets."""

import pytest
from pydantic import ValidationError

from dusense.core.config import Settings


def test_dev_defaults_have_no_hardcoded_secrets() -> None:
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.secret_key == ""
    assert s.system_db_password == ""
    assert s.admin_email == ""
    assert s.admin_password == ""


def test_production_requires_secret_key_and_db_password() -> None:
    with pytest.raises(ValidationError, match="DUSENSE_SECRET_KEY"):
        Settings(env="production", system_db_password="strong-db-password", _env_file=None)  # type: ignore[call-arg]

    with pytest.raises(ValidationError, match="DUSENSE_SYSTEM_DB_PASSWORD"):
        Settings(env="production", secret_key="a" * 32, _env_file=None)  # type: ignore[call-arg]

    with pytest.raises(ValidationError, match="DUSENSE_ADMIN_EMAIL"):
        Settings(
            env="production",
            secret_key="a" * 32,
            system_db_password="strong-db-password",
            demo_auto_seed=True,
            _env_file=None,  # type: ignore[call-arg]
        )

    ok = Settings(
        env="production",
        secret_key="a" * 32,
        system_db_password="strong-db-password",
        demo_auto_seed=True,
        admin_email="admin@company.com",
        admin_password="StrongPassword!234",
        _env_file=None,  # type: ignore[call-arg]
    )
    assert ok.env == "production"
