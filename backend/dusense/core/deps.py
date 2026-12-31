"""FastAPI authentication, RBAC permission checks, and DuckDB engine dependencies."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from dusense.core.config import Settings, get_settings
from dusense.core.security import Principal, decode_token
from dusense.db.duckdb_engine import DuckDBQueryEngine
from dusense.db.system_db import User, get_db_session

ACCESS_COOKIE = "dusense_access"
REFRESH_COOKIE = "dusense_refresh"


@lru_cache(maxsize=1)
def get_query_engine() -> DuckDBQueryEngine:
    return DuckDBQueryEngine(get_settings())


def _extract_token(
    access_cookie: str | None,
    authorization: str | None,
) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return access_cookie


def get_current_principal(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
    access_cookie: Annotated[str | None, Cookie(alias=ACCESS_COOKIE)] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> Principal:
    token = _extract_token(access_cookie, authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        payload = decode_token(
            token, settings.secret_key, settings.jwt_algorithm, expected_type="access"
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    user = session.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )

    return Principal(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role_name=user.role.name,
        permissions=frozenset(user.role.permissions or []),
        allowed_company_ids=tuple(user.allowed_company_ids)
        if user.allowed_company_ids is not None
        else None,
        allowed_sales_team_ids=tuple(user.allowed_sales_team_ids)
        if user.allowed_sales_team_ids is not None
        else None,
        allowed_warehouse_ids=tuple(user.allowed_warehouse_ids)
        if user.allowed_warehouse_ids is not None
        else None,
    )


def require_permission(permission: str):
    """Dependency enforcing RBAC permission (deny-by-default)."""

    def _checker(principal: Annotated[Principal, Depends(get_current_principal)]) -> Principal:
        if not principal.has_permission(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return principal

    return _checker
