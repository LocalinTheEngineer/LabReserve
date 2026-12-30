"""Application service layer coordinating transactions, idempotency, and rules."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from typing import Any

from app.clock import Clock
from app.config import Settings
from app.db import immediate_transaction
from app.domain import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ReservationStatus,
    ValidationRuleError,
    assert_transition_allowed,
    validate_reservation_window,
)
from app.metrics import MetricsRegistry
from app.repository import ReservationRepository


def _hash_request(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ReservationService:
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

    def create_reservation(
        self,
        user_id: int,
        resource_id: int,
        start_time: datetime,
        end_time: datetime,
        purpose: str = "Genel Calisma",
        idempotency_key: str | None = None,
        actor_user_id: int | None = None,
    ) -> tuple[dict[str, Any], int, bool]:
        """Create a reservation atomically.

        ``actor_user_id`` (Week 9): when given, a student may only create
        reservations for themselves; an admin may create on behalf of others.

        Returns: (response_body, status_code, is_idempotent_replay)
        """
        now = self.clock.now()
        if actor_user_id is not None and actor_user_id != user_id:
            actor = self.repo.get_user(actor_user_id)
            if actor is None or actor["role"] != "admin":
                raise ForbiddenError(
                    "CANNOT_RESERVE_FOR_OTHER_USER",
                    "Ogrenciler yalnizca kendi adlarina rezervasyon olusturabilir.",
                )
        start_utc, end_utc = validate_reservation_window(
            start_time=start_time,
            end_time=end_time,
            now=now,
            min_minutes=self.settings.min_reservation_duration_minutes,
            max_minutes=self.settings.max_reservation_duration_minutes,
        )
        normalized_purpose = (purpose or "Genel Calisma").strip()
        if not normalized_purpose:
            normalized_purpose = "Genel Calisma"

        req_payload = {
            "user_id": user_id,
            "resource_id": resource_id,
            "start_time": start_utc.isoformat(),
            "end_time": end_utc.isoformat(),
            "purpose": normalized_purpose,
        }
        req_hash = _hash_request(req_payload)

        with immediate_transaction(self.conn):
            if idempotency_key:
                existing_key = self.repo.get_idempotency_record(idempotency_key)
                if existing_key is not None:
                    if existing_key["request_hash"] != req_hash or existing_key["user_id"] != user_id:
                        raise ConflictError(
                            "IDEMPOTENCY_KEY_REUSE",
                            "Bu Idempotency-Key daha once farkli bir istek icin kullanildi.",
                        )
                    self.metrics.record_event("idempotent_replays")
                    return (
                        json.loads(existing_key["response_body"]),
                        int(existing_key["response_status"]),
                        True,
                    )

            user = self.repo.get_user(user_id)
            if user is None:
                raise NotFoundError("USER_NOT_FOUND", "Kullanici bulunamadi.")

            resource = self.repo.get_resource(resource_id)
            if resource is None or not resource["is_active"]:
                raise NotFoundError("RESOURCE_NOT_FOUND", "Aktif kaynak bulunamadi.")

            active_count = self.repo.count_active_for_user(user_id, now.isoformat())
            if active_count >= self.settings.max_active_reservations_per_user:
                raise ValidationRuleError(
                    "MAX_ACTIVE_LIMIT_REACHED",
                    f"Kullanici basina en fazla {self.settings.max_active_reservations_per_user} aktif rezervasyon olabilir.",
                )

            conflict = self.repo.has_overlapping_reservation(
                resource_id=resource_id,
                start_iso=start_utc.isoformat(),
                end_iso=end_utc.isoformat(),
            )
            if conflict is not None:
                self.metrics.record_event("reservation_conflicts")
                raise ConflictError(
                    "TIME_SLOT_CONFLICT",
                    "Secilen zaman araliginda bu kaynak baska bir rezervasyon ile cakisiyor.",
                )

            created = self.repo.create_reservation(
                user_id=user_id,
                resource_id=resource_id,
                start_iso=start_utc.isoformat(),
                end_iso=end_utc.isoformat(),
                now_iso=now.isoformat(),
                purpose=normalized_purpose,
            )

            self.repo.record_audit(
                actor_user_id=actor_user_id if actor_user_id is not None else user_id,
                action="reservation.created",
                entity_type="reservation",
                entity_id=str(created["id"]),
                details={"resource_id": resource_id, "idempotent": bool(idempotency_key)},
                now_iso=now.isoformat(),
            )

            if idempotency_key:
                self.repo.save_idempotency_record(
                    key=idempotency_key,
                    user_id=user_id,
                    request_hash=req_hash,
                    response_status=201,
                    response_body=created,
                    created_at=now,
                )

        return created, 201, False

    # ------------------------------------------------------------------
    # Authorization helpers (Week 9 - Member B)
    # ------------------------------------------------------------------
    def _require_owner_or_admin(self, reservation: dict[str, Any], actor_user_id: int) -> dict[str, Any]:
        """Object-level authorization (OWASP API1:2023 BOLA / IDOR).

        A student may only act on their own reservation; an admin may act on any.
        """
        actor = self.repo.get_user(actor_user_id)
        if actor is None:
            raise ForbiddenError("ACTOR_NOT_FOUND", "Islemi yapan kullanici bulunamadi.")
        if actor["role"] != "admin" and reservation["user_id"] != actor_user_id:
            raise ForbiddenError(
                "NOT_RESERVATION_OWNER",
                "Bu rezervasyon size ait degil; yalnizca sahibi veya admin islem yapabilir.",
            )
        return actor

    def _audit_denied(self, actor_user_id: int, action: str, reservation_id: int, code: str) -> None:
        """Persist denied attempts after the main transaction has rolled back."""
        with immediate_transaction(self.conn):
            self.repo.record_audit(
                actor_user_id=actor_user_id,
                action="authz.denied",
                entity_type="reservation",
                entity_id=str(reservation_id),
                details={"attempted_action": action, "reason": code},
                now_iso=self.clock.now().isoformat(),
            )
        self.metrics.record_event("authz_denied")

    def cancel_reservation(self, reservation_id: int, actor_user_id: int) -> dict[str, Any]:
        now = self.clock.now()
        try:
            with immediate_transaction(self.conn):
                res = self.repo.get_reservation(reservation_id)
                if res is None:
                    raise NotFoundError("RESERVATION_NOT_FOUND", "Rezervasyon bulunamadi.")
                self._require_owner_or_admin(res, actor_user_id)
                current_status = ReservationStatus(res["status"])
                assert_transition_allowed(current_status, ReservationStatus.CANCELLED)
                updated = self.repo.update_status(
                    reservation_id=reservation_id,
                    new_status=ReservationStatus.CANCELLED.value,
                    now_iso=now.isoformat(),
                )
                self.repo.record_audit(
                    actor_user_id=actor_user_id,
                    action="reservation.cancelled",
                    entity_type="reservation",
                    entity_id=str(reservation_id),
                    details={"previous_status": current_status.value, "owner_user_id": res["user_id"]},
                    now_iso=now.isoformat(),
                )
        except ForbiddenError as exc:
            self._audit_denied(actor_user_id, "reservation.cancel", reservation_id, exc.code)
            raise
        return updated

    def check_in(self, reservation_id: int, actor_user_id: int) -> dict[str, Any]:
        now = self.clock.now()
        try:
            with immediate_transaction(self.conn):
                res = self.repo.get_reservation(reservation_id)
                if res is None:
                    raise NotFoundError("RESERVATION_NOT_FOUND", "Rezervasyon bulunamadi.")
                self._require_owner_or_admin(res, actor_user_id)
                current_status = ReservationStatus(res["status"])
                assert_transition_allowed(current_status, ReservationStatus.CHECKED_IN)
                updated = self.repo.update_status(
                    reservation_id=reservation_id,
                    new_status=ReservationStatus.CHECKED_IN.value,
                    now_iso=now.isoformat(),
                    checked_in_at=now.isoformat(),
                )
                self.repo.record_audit(
                    actor_user_id=actor_user_id,
                    action="reservation.checked_in",
                    entity_type="reservation",
                    entity_id=str(reservation_id),
                    details={"previous_status": current_status.value, "owner_user_id": res["user_id"]},
                    now_iso=now.isoformat(),
                )
        except ForbiddenError as exc:
            self._audit_denied(actor_user_id, "reservation.check_in", reservation_id, exc.code)
            raise
        return updated

    def run_auto_expire(self) -> int:
        if not self.settings.enable_auto_expire:
            return 0
        now = self.clock.now()
        with immediate_transaction(self.conn):
            return self.repo.expire_overdue_confirmed(now.isoformat())
