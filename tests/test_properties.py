"""Property-based tests with Hypothesis - Week 8 (Member B).

Instead of a few hand-picked examples, Hypothesis generates hundreds of inputs
and shrinks any counter-example to a minimal failing case.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.clock import FixedClock
from app.config import Settings
from app.db import connect
from app.domain import DomainError, intervals_overlap, validate_reservation_window
from app.metrics import MetricsRegistry
from app.migrator import apply_migrations
from app.security import hash_password, verify_password
from app.seed import seed_database
from app.service import ReservationService

BASE = datetime(2027, 1, 10, 8, 0, tzinfo=timezone.utc)

# An interval is (start_minute, length_minutes) relative to BASE.
interval = st.tuples(st.integers(min_value=0, max_value=24 * 60), st.integers(min_value=1, max_value=8 * 60))


def _to_dt(iv: tuple[int, int]) -> tuple[datetime, datetime]:
    start = BASE + timedelta(minutes=iv[0])
    return start, start + timedelta(minutes=iv[1])


@given(interval, interval)
def test_overlap_is_symmetric(a, b) -> None:
    """overlap(A, B) == overlap(B, A) for every pair of intervals."""
    a0, a1 = _to_dt(a)
    b0, b1 = _to_dt(b)
    assert intervals_overlap(a0, a1, b0, b1) == intervals_overlap(b0, b1, a0, a1)


@given(interval, interval)
def test_overlap_matches_minute_set_oracle(a, b) -> None:
    """Half-open [start, end) semantics: overlap iff the minute sets intersect."""
    a0, a1 = _to_dt(a)
    b0, b1 = _to_dt(b)
    minutes_a = set(range(a[0], a[0] + a[1]))
    minutes_b = set(range(b[0], b[0] + b[1]))
    assert intervals_overlap(a0, a1, b0, b1) == bool(minutes_a & minutes_b)


@given(interval, st.integers(min_value=1, max_value=8 * 60))
def test_touching_intervals_never_overlap(a, length_b) -> None:
    a0, a1 = _to_dt(a)
    assert intervals_overlap(a0, a1, a1, a1 + timedelta(minutes=length_b)) is False


@given(interval)
def test_interval_always_overlaps_itself(a) -> None:
    a0, a1 = _to_dt(a)
    assert intervals_overlap(a0, a1, a0, a1) is True


@given(st.integers(min_value=-120, max_value=600), st.integers(min_value=-60, max_value=400))
def test_validate_window_accepts_exactly_the_valid_region(offset_min, duration_min) -> None:
    """Accepted  <=>  start >= now  and  30 <= duration <= 240 (min/max from Settings)."""
    start = BASE + timedelta(minutes=offset_min)
    end = start + timedelta(minutes=duration_min)
    should_accept = offset_min >= 0 and 30 <= duration_min <= 240
    try:
        validate_reservation_window(start, end, now=BASE, min_minutes=30, max_minutes=240)
        accepted = True
    except DomainError:
        accepted = False
    assert accepted == should_accept


@settings(max_examples=25, deadline=None)
@given(st.text(min_size=1, max_size=64), st.text(min_size=1, max_size=8))
def test_password_hash_roundtrip_and_wrong_password(password, suffix) -> None:
    stored_a = hash_password(password, iterations=1000)
    stored_b = hash_password(password, iterations=1000)
    assert stored_a.startswith("pbkdf2_sha256$1000$")
    assert stored_a != stored_b  # random per-hash salt
    if len(password) >= 8:
        assert password not in stored_a
    assert verify_password(password, stored_a) is True
    assert verify_password(password + suffix, stored_a) is False


@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(st.tuples(st.integers(0, 40), st.integers(1, 8)), min_size=1, max_size=12))
def test_service_never_persists_overlapping_reservations(requests) -> None:
    """System-level invariant: whatever sequence of requests arrives, the DB never
    contains two active reservations for the same resource that overlap."""
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "prop.db"
        conn = connect(db_path)
        apply_migrations(conn)
        seed_database(conn, password_iterations=1000)
        svc = ReservationService(
            conn=conn,
            settings=Settings(db_path=db_path, max_active_reservations_per_user=1000),
            clock=FixedClock(BASE),
            metrics=MetricsRegistry(),
        )
        for start_slot, length_slots in requests:  # 15-minute slots
            start = BASE + timedelta(minutes=15 * start_slot)
            end = start + timedelta(minutes=max(30, 15 * length_slots))
            try:
                svc.create_reservation(1, 1, start, end)
            except DomainError:
                pass
        rows = conn.execute(
            "SELECT start_time, end_time FROM reservations WHERE status IN ('confirmed','checked_in');"
        ).fetchall()
        conn.close()
    spans = [(datetime.fromisoformat(r["start_time"]), datetime.fromisoformat(r["end_time"])) for r in rows]
    for i in range(len(spans)):
        for j in range(i + 1, len(spans)):
            assert not intervals_overlap(*spans[i], *spans[j])
