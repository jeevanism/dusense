"""Standalone authentication endpoints (Argon2id + HTTP-only JWT cookies)."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from dusense.core.config import Settings, get_settings
from dusense.core.deps import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    get_current_principal,
)
from dusense.core.security import (
    Principal,
    SlidingWindowRateLimiter,
    create_token,
    decode_token,
    verify_password,
)
from dusense.db.system_db import User, get_db_session, record_audit

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_rate_limiter = SlidingWindowRateLimiter(max_attempts=20, window_seconds=60)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


def _set_auth_cookies(response: Response, settings: Settings, user_id: int) -> tuple[str, str]:
    access_token = create_token(
        subject=str(user_id),
        secret_key=settings.secret_key,
        algorithm=settings.jwt_algorithm,
        token_type="access",
        expires_delta=timedelta(minutes=settings.access_token_ttl_minutes),
    )
    refresh_token = create_token(
        subject=str(user_id),
        secret_key=settings.secret_key,
        algorithm=settings.jwt_algorithm,
        token_type="refresh",
        expires_delta=timedelta(days=settings.refresh_token_ttl_days),
    )
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.access_token_ttl_minutes * 60,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_ttl_days * 86_400,
    )
    return access_token, refresh_token


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    client_ip = request.client.host if request.client else "unknown"
    email = payload.email.strip().lower()
    if not _rate_limiter.allow(f"{client_ip}:{email}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait a minute.",
        )

    user = session.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None or not verify_password(payload.password, user.password_hash):
        record_audit(session, user_id=None, action="auth.login_failed", resource=email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    access_token, _ = _set_auth_cookies(response, settings, user.id)
    record_audit(session, user_id=user.id, action="auth.login", resource=email)
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "user_id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role_name": user.role.name,
            "permissions": sorted(user.role.permissions or []),
            "allowed_company_ids": user.allowed_company_ids,
            "allowed_sales_team_ids": user.allowed_sales_team_ids,
        },
    }


@router.post("/refresh")
def refresh(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
    refresh_cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> dict[str, str]:
    if not refresh_cookie:
        raise HTTPException(status_code=401, detail="Missing refresh token.")
    try:
        payload = decode_token(
            refresh_cookie, settings.secret_key, settings.jwt_algorithm, expected_type="refresh"
        )
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid refresh token.") from exc

    user = session.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if user is None:
        raise HTTPException(status_code=401, detail="User inactive.")
    access_token, _ = _set_auth_cookies(response, settings, user.id)
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/logout")
def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(ACCESS_COOKIE)
    response.delete_cookie(REFRESH_COOKIE)
    return {"status": "logged_out"}


@router.get("/me")
def me(principal: Annotated[Principal, Depends(get_current_principal)]) -> dict[str, object]:
    return principal.to_dict()
