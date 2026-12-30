"""Pure domain rules, invariants, and reservation state machine (Week 3 & Week 5)."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum


class ReservationStatus(StrEnum):
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


ALLOWED_TRANSITIONS: dict[ReservationStatus, set[ReservationStatus]] = {
    ReservationStatus.CONFIRMED: {
        ReservationStatus.CHECKED_IN,
        ReservationStatus.CANCELLED,
        ReservationStatus.EXPIRED,
    },
    ReservationStatus.CHECKED_IN: set(),
    ReservationStatus.CANCELLED: set(),
    ReservationStatus.EXPIRED: set(),
}


class DomainError(Exception):
    """Base error mapped cleanly to HTTP responses."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class ValidationRuleError(DomainError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code=code, message=message, status_code=422)


class ConflictError(DomainError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code=code, message=message, status_code=409)


class NotFoundError(DomainError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code=code, message=message, status_code=404)


class AuthenticationError(DomainError):
    """401: missing/invalid/expired credentials (Week 9)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(code=code, message=message, status_code=401)


class ForbiddenError(DomainError):
    """403: authenticated but not allowed (RBAC / ownership-IDOR) (Week 9)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(code=code, message=message, status_code=403)


class TooManyRequestsError(DomainError):
    """429: brute-force protection on login (Week 9)."""

    def __init__(self, code: str, message: str, retry_after_seconds: int = 60) -> None:
        super().__init__(code=code, message=message, status_code=429)
        self.retry_after_seconds = retry_after_seconds


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def intervals_overlap(
    start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime
) -> bool:
    """Half-open interval [start, end) overlap check: touching edges are allowed."""
    a0, a1 = ensure_utc(start_a), ensure_utc(end_a)
    b0, b1 = ensure_utc(start_b), ensure_utc(end_b)
    return a0 < b1 and b0 < a1


def validate_reservation_window(
    start_time: datetime,
    end_time: datetime,
    now: datetime,
    min_minutes: int = 30,
    max_minutes: int = 240,
) -> tuple[datetime, datetime]:
    start = ensure_utc(start_time)
    end = ensure_utc(end_time)
    current = ensure_utc(now)

    if start >= end:
        raise ValidationRuleError(
            "INVALID_TIME_RANGE",
            "Baslangic zamani bitis zamanindan once olmalidir.",
        )
    if start < current:
        raise ValidationRuleError(
            "PAST_TIME_NOT_ALLOWED",
            "Gecmis bir zaman araligi icin rezervasyon olusturulamaz.",
        )
    duration_minutes = (end - start).total_seconds() / 60.0
    if duration_minutes < min_minutes:
        raise ValidationRuleError(
            "DURATION_TOO_SHORT",
            f"Rezervasyon suresi en az {min_minutes} dakika olmalidir.",
        )
    if duration_minutes > max_minutes:
        raise ValidationRuleError(
            "DURATION_TOO_LONG",
            f"Rezervasyon suresi en fazla {max_minutes} dakika olabilir.",
        )
    return start, end


def assert_transition_allowed(
    current: ReservationStatus, target: ReservationStatus
) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ConflictError(
            "INVALID_STATE_TRANSITION",
            f"'{current.value}' durumundan '{target.value}' durumuna gecilemez.",
        )
