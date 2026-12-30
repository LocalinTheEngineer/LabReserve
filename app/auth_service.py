"""Authentication service: login, logout and bearer-token resolution (Week 9 - Member B)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from typing import Any

from app.clock import Clock
from app.config import Settings
from app.db import immediate_transaction
from app.domain import AuthenticationError, TooManyRequestsError
from app.metrics import MetricsRegistry
from app.repository import ReservationRepository
from app.security import (
    LoginThrottle,
    dummy_verify,
    generate_session_token,
    hash_password,
    hash_session_token,
    parse_iterations,
    verify_password,
)

PUBLIC_USER_FIELDS = ("id", "student_no", "full_name", "email", "role")
# Single generic message for every credential failure: no user enumeration (WSTG-IDNT-04).
INVALID_CREDENTIALS_MSG = "E-posta veya sifre hatali."


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {k: user[k] for k in PUBLIC_USER_FIELDS}


class AuthService:
    def __init__(
        self,
        conn: sqlite3.Connection,
        settings: Settings,
        clock: Clock,
        metrics: MetricsRegistry,
    ) -> None:
        self.conn = conn
        self.settings = settings
        self.clock = clock
        self.metrics = metrics
        self.repo = ReservationRepository(conn)
        self.throttle = LoginThrottle(
            max_failures=settings.login_max_failures,
            lockout=timedelta(minutes=settings.login_lockout_minutes),
        )

    def login(self, email: str, password: str) -> dict[str, Any]:
        now = self.clock.now()
        key = email.strip().lower()

        wait_s = self.throttle.seconds_until_unlock(key, now)
        if wait_s > 0:
            self.metrics.record_event("login_locked")
            raise TooManyRequestsError(
                "LOGIN_TEMPORARILY_LOCKED",
                "Cok fazla hatali giris denemesi. Lutfen daha sonra tekrar deneyin.",
                retry_after_seconds=wait_s,
            )

        user = self.repo.get_user_auth_by_email(key)
        if user is None:
            dummy_verify(password, self.settings.password_hash_iterations)
            ok = False
        else:
            ok = verify_password(password, user.get("password_hash"))

        if not ok:
            self.throttle.register_failure(key, now)
            self.metrics.record_event("login_failures")
            with immediate_transaction(self.conn):
                self.repo.record_audit(
                    actor_user_id=user["id"] if user else None,
                    action="auth.login_failed",
                    entity_type="user",
                    entity_id=str(user["id"]) if user else "unknown",
                    details={"email": key},
                    now_iso=now.isoformat(),
                )
            raise AuthenticationError("INVALID_CREDENTIALS", INVALID_CREDENTIALS_MSG)

        self.throttle.register_success(key)
        token = generate_session_token()
        expires = now + timedelta(minutes=self.settings.session_ttl_minutes)
        with immediate_transaction(self.conn):
            # Transparent re-hash when the configured work factor was increased.
            stored_iter = parse_iterations(user["password_hash"]) or 0
            if stored_iter < self.settings.password_hash_iterations:
                self.repo.set_password_hash(
                    user["id"], hash_password(password, iterations=self.settings.password_hash_iterations)
                )
            self.repo.create_session(
                token_hash=hash_session_token(token),
                user_id=user["id"],
                now_iso=now.isoformat(),
                expires_iso=expires.isoformat(),
            )
            self.repo.record_audit(
                actor_user_id=user["id"],
                action="auth.login_success",
                entity_type="user",
                entity_id=str(user["id"]),
                details={},
                now_iso=now.isoformat(),
            )
        self.metrics.record_event("login_success")
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires.isoformat(),
            "user": public_user(user),
        }

    def resolve_token(self, token: str | None) -> dict[str, Any]:
        if not token:
            raise AuthenticationError("AUTH_REQUIRED", "Bu islem icin giris yapmalisiniz.")
        user = self.repo.get_session_user(hash_session_token(token), self.clock.now().isoformat())
        if user is None:
            raise AuthenticationError(
                "INVALID_OR_EXPIRED_TOKEN", "Oturum gecersiz veya suresi dolmus. Lutfen tekrar giris yapin."
            )
        return user

    def logout(self, token: str, user_id: int) -> None:
        now_iso = self.clock.now().isoformat()
        with immediate_transaction(self.conn):
            self.repo.revoke_session(hash_session_token(token), now_iso)
            self.repo.record_audit(
                actor_user_id=user_id,
                action="auth.logout",
                entity_type="user",
                entity_id=str(user_id),
                details={},
                now_iso=now_iso,
            )
