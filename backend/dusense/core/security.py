"""Standalone Auth (Argon2id + JWT), Principal, RBAC templates & login rate limiter."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "sales:read",
        "mrp:read",
        "cost:read",
        "export:run",
        "ai:use",
        "dashboard:manage",
        "admin:sync",
        "admin:users",
        "admin:llm",
    }
)

STARTER_ROLES: dict[str, tuple[str, list[str]]] = {
    "Admin": ("Full platform administration and analytics access", sorted(ALL_PERMISSIONS)),
    "Executive": (
        "CEO / CFO cross-company Sales & Manufacturing analytics",
        ["sales:read", "mrp:read", "cost:read", "export:run", "ai:use", "dashboard:manage"],
    ),
    "Sales Head": (
        "Sales vertical dashboards, stories, DataGrid and exports",
        ["sales:read", "export:run", "ai:use", "dashboard:manage"],
    ),
    "Plant Head": (
        "Manufacturing vertical dashboards, costs, DataGrid and exports",
        ["mrp:read", "cost:read", "export:run", "ai:use", "dashboard:manage"],
    ),
    "Viewer": ("Read-only dashboards and DataGrid access", ["sales:read"]),
}


@dataclass(frozen=True)
class Principal:
    """Authenticated user with explicit RBAC permissions and deny-by-default RLS scopes.

    RLS convention:
    - ``None`` means *unrestricted* (all rows allowed — grant explicitly only to Admins/Execs).
    - ``[]`` (empty list) means **DENY ALL** (0 rows returned).
    - ``[1, 2]`` restricts queries strictly to those IDs.
    """

    user_id: int
    email: str
    full_name: str
    role_name: str
    permissions: frozenset[str]
    allowed_company_ids: tuple[int, ...] | None
    allowed_sales_team_ids: tuple[int, ...] | None
    allowed_warehouse_ids: tuple[int, ...] | None = None

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "email": self.email,
            "full_name": self.full_name,
            "role_name": self.role_name,
            "permissions": sorted(self.permissions),
            "allowed_company_ids": list(self.allowed_company_ids)
            if self.allowed_company_ids is not None
            else None,
            "allowed_sales_team_ids": list(self.allowed_sales_team_ids)
            if self.allowed_sales_team_ids is not None
            else None,
            "allowed_warehouse_ids": list(self.allowed_warehouse_ids)
            if self.allowed_warehouse_ids is not None
            else None,
        }


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_token(
    subject: str,
    secret_key: str,
    algorithm: str,
    token_type: str,
    expires_delta: timedelta,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "typ": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_token(
    token: str,
    secret_key: str,
    algorithm: str,
    expected_type: str,
) -> dict[str, Any]:
    payload = jwt.decode(token, secret_key, algorithms=[algorithm])
    if payload.get("typ") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe in-memory login rate limiter (swap for Redis in multi-node K8s)."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 60) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_attempts:
                return False
            bucket.append(now)
            return True
