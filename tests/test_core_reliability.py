"""Core reliability tests for Member A's scope (domain, idempotency, concurrency, migration)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.clock import FixedClock
from app.config import Settings
from app.db import connect
from app.domain import ConflictError, ValidationRuleError, intervals_overlap
from app.metrics import MetricsRegistry
from app.migrator import apply_migrations, get_applied_versions
from app.seed import seed_database
from app.service import ReservationService


def _make_service(tmp_path: Path, max_active: int = 3):
    db_path = tmp_path / "test.db"
    conn = connect(db_path)
    apply_migrations(conn)
    seed_database(conn)
    clock = FixedClock(datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc))
    settings = Settings(db_path=db_path, max_active_reservations_per_user=max_active)
    svc = ReservationService(conn=conn, settings=settings, clock=clock, metrics=MetricsRegistry())
    return conn, svc, clock


def test_half_open_intervals_allow_touching_slots() -> None:
    t0 = datetime(2027, 1, 10, 10, 0, tzinfo=timezone.utc)
    t1 = datetime(2027, 1, 10, 11, 0, tzinfo=timezone.utc)
    t2 = datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc)
    assert intervals_overlap(t0, t1, t1, t2) is False
    assert intervals_overlap(t0, t2, t1, t2) is True


def test_overlap_rejected_and_touching_allowed(tmp_path: Path) -> None:
    conn, svc, clock = _make_service(tmp_path)
    start = clock.now() + timedelta(hours=1)
    end = start + timedelta(hours=1)

    first, status, replay = svc.create_reservation(1, 1, start, end)
    assert status == 201 and replay is False and first["status"] == "confirmed"

    with pytest.raises(ConflictError) as exc:
        svc.create_reservation(2, 1, start + timedelta(minutes=15), end + timedelta(minutes=15))
    assert exc.value.code == "TIME_SLOT_CONFLICT"

    # Touching boundary [end, end+1h) must succeed
    adjacent, status2, _ = svc.create_reservation(2, 1, end, end + timedelta(hours=1))
    assert status2 == 201 and adjacent["id"] != first["id"]
    conn.close()


def test_idempotency_replay_and_key_reuse_conflict(tmp_path: Path) -> None:
    conn, svc, clock = _make_service(tmp_path)
    start = clock.now() + timedelta(hours=2)
    end = start + timedelta(hours=1)

    body1, status1, replay1 = svc.create_reservation(
        1, 1, start, end, idempotency_key="req-abc-123"
    )
    body2, status2, replay2 = svc.create_reservation(
        1, 1, start, end, idempotency_key="req-abc-123"
    )
    assert status1 == 201 and replay1 is False
    assert status2 == 201 and replay2 is True
    assert body1["id"] == body2["id"]

    with pytest.raises(ConflictError) as exc:
        svc.create_reservation(
            1, 2, start, end, idempotency_key="req-abc-123"
        )
    assert exc.value.code == "IDEMPOTENCY_KEY_REUSE"
    conn.close()


def test_past_and_invalid_duration_rejected(tmp_path: Path) -> None:
    conn, svc, clock = _make_service(tmp_path)
    now = clock.now()

    with pytest.raises(ValidationRuleError):
        svc.create_reservation(1, 1, now - timedelta(minutes=5), now + timedelta(minutes=55))

    with pytest.raises(ValidationRuleError):
        svc.create_reservation(1, 1, now + timedelta(hours=1), now + timedelta(hours=1, minutes=10))
    conn.close()


def test_state_machine_and_auto_expire_with_fixed_clock(tmp_path: Path) -> None:
    conn, svc, clock = _make_service(tmp_path)
    start = clock.now() + timedelta(hours=1)
    end = start + timedelta(hours=1)
    created, _, _ = svc.create_reservation(1, 1, start, end)

    cancelled = svc.cancel_reservation(created["id"], actor_user_id=1)
    assert cancelled["status"] == "cancelled"

    with pytest.raises(ConflictError):
        svc.check_in(created["id"], actor_user_id=1)

    # Create another reservation and advance clock past end_time
    r2, _, _ = svc.create_reservation(1, 2, start, end)
    clock.advance(timedelta(hours=3))
    expired_count = svc.run_auto_expire()
    assert expired_count == 1
    assert svc.repo.get_reservation(r2["id"])["status"] == "expired"
    conn.close()


def test_backward_compatible_v1_to_v2_migration(tmp_path: Path) -> None:
    db_path = tmp_path / "mig.db"
    conn = connect(db_path)
    applied_v1 = apply_migrations(conn, target_version="v001_initial")
    assert applied_v1 == ["v001_initial"]
    seed_database(conn)

    # Insert a v1-shaped row before v002 exists
    conn.execute(
        """
        INSERT INTO reservations (user_id, resource_id, start_time, end_time, status, created_at, updated_at)
        VALUES (1, 1, '2027-01-10T10:00:00+00:00', '2027-01-10T11:00:00+00:00', 'confirmed',
                '2027-01-10T09:00:00+00:00', '2027-01-10T09:00:00+00:00');
        """
    )

    # Pin target to v002 so later migrations (e.g. v003 auth, Member B) do not change this check.
    applied_v2 = apply_migrations(conn, target_version="v002_add_purpose_and_checkin")
    assert applied_v2 == ["v002_add_purpose_and_checkin"]
    assert get_applied_versions(conn) == ["v001_initial", "v002_add_purpose_and_checkin"]

    row = conn.execute("SELECT purpose, checked_in_at FROM reservations WHERE id = 1;").fetchone()
    assert row["purpose"] == "Genel Calisma"
    assert row["checked_in_at"] is None
    conn.close()
