"""Normal / boundary / invalid input tests at the HTTP layer - Week 8 (Member B)."""

from __future__ import annotations

import pytest
from conftest import reservation_payload

URL = "/api/v1/reservations"


# ---------------------------------------------------------------- normal
def test_normal_reservation_created_for_token_owner(client, student_a) -> None:
    resp = client.post(URL, json=reservation_payload(purpose="Bitirme calismasi"), headers=student_a)
    assert resp.status_code == 201
    body = resp.json()
    assert body["user_id"] == 1 and body["status"] == "confirmed" and body["purpose"] == "Bitirme calismasi"
    assert resp.headers["X-Idempotent-Replay"] == "false"


def test_resources_are_public_and_listed(client) -> None:
    resp = client.get("/api/v1/resources")
    assert resp.status_code == 200 and len(resp.json()) == 4


# ---------------------------------------------------------------- boundary
@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(29, 422), (30, 201), (240, 201), (241, 422)],
    ids=["29dk-alt-sinir-disi", "30dk-alt-sinir", "240dk-ust-sinir", "241dk-ust-sinir-disi"],
)
def test_duration_boundaries(client, student_a, minutes, expected) -> None:
    resp = client.post(URL, json=reservation_payload(minutes=minutes), headers=student_a)
    assert resp.status_code == expected, resp.text


@pytest.mark.parametrize(("length", "expected"), [(120, 201), (121, 422)])
def test_purpose_length_boundary(client, student_a, length, expected) -> None:
    resp = client.post(URL, json=reservation_payload(purpose="x" * length), headers=student_a)
    assert resp.status_code == expected


def test_start_exactly_now_is_allowed(client, student_a) -> None:
    resp = client.post(URL, json=reservation_payload(hours_from_now=0), headers=student_a)
    assert resp.status_code == 201


def test_touching_slots_allowed_but_one_minute_overlap_rejected(client, student_a, student_b) -> None:
    assert client.post(URL, json=reservation_payload(hours_from_now=2), headers=student_a).status_code == 201
    # [11:00,12:00) exists. [12:00,13:00) touches -> allowed.
    assert client.post(URL, json=reservation_payload(hours_from_now=3), headers=student_b).status_code == 201
    # [10:01,11:01) overlaps by one minute -> 409.
    from datetime import timedelta

    from conftest import BASE_NOW

    start = BASE_NOW + timedelta(hours=1, minutes=1)
    body = {"resource_id": 1, "start_time": start.isoformat(), "end_time": (start + timedelta(hours=1)).isoformat()}
    resp = client.post(URL, json=body, headers=student_b)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "TIME_SLOT_CONFLICT"


def test_max_active_limit_boundary(client, student_a) -> None:
    for i in range(3):  # default limit = 3
        assert client.post(URL, json=reservation_payload(hours_from_now=1 + i * 2), headers=student_a).status_code == 201
    fourth = client.post(URL, json=reservation_payload(hours_from_now=10), headers=student_a)
    assert fourth.status_code == 422 and fourth.json()["error"]["code"] == "MAX_ACTIVE_LIMIT_REACHED"


# ---------------------------------------------------------------- invalid
@pytest.mark.parametrize(
    "payload",
    [
        {"resource_id": 0, "start_time": "2027-01-10T10:00:00Z", "end_time": "2027-01-10T11:00:00Z"},
        {"resource_id": -5, "start_time": "2027-01-10T10:00:00Z", "end_time": "2027-01-10T11:00:00Z"},
        {"resource_id": "abc", "start_time": "2027-01-10T10:00:00Z", "end_time": "2027-01-10T11:00:00Z"},
        {"resource_id": 1, "start_time": "not-a-date", "end_time": "2027-01-10T11:00:00Z"},
        {"resource_id": 1, "start_time": "2027-01-10T10:00:00Z"},
        {},
    ],
    ids=["id-sifir", "id-negatif", "id-metin", "tarih-bozuk", "bitis-eksik", "bos-govde"],
)
def test_invalid_schema_rejected_with_422(client, student_a, payload) -> None:
    assert client.post(URL, json=payload, headers=student_a).status_code == 422


def test_end_before_start_rejected(client, student_a) -> None:
    body = {"resource_id": 1, "start_time": "2027-01-10T12:00:00Z", "end_time": "2027-01-10T11:00:00Z"}
    resp = client.post(URL, json=body, headers=student_a)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "INVALID_TIME_RANGE"


def test_past_start_rejected(client, student_a) -> None:
    body = {"resource_id": 1, "start_time": "2027-01-10T08:00:00Z", "end_time": "2027-01-10T09:30:00Z"}
    resp = client.post(URL, json=body, headers=student_a)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "PAST_TIME_NOT_ALLOWED"


def test_unknown_resource_returns_404(client, student_a) -> None:
    assert client.post(URL, json=reservation_payload(resource_id=999), headers=student_a).status_code == 404


def test_mass_assignment_of_status_is_rejected(client, student_a) -> None:
    resp = client.post(URL, json=reservation_payload(status="checked_in"), headers=student_a)
    assert resp.status_code == 422


def test_sql_injection_like_input_is_treated_as_data(client, student_a, admin) -> None:
    evil = "x'); DROP TABLE reservations; --"
    resp = client.post(URL, json=reservation_payload(purpose=evil), headers=student_a)
    assert resp.status_code == 201 and resp.json()["purpose"] == evil
    assert client.get("/api/v1/reservations", headers=admin).status_code == 200


def test_login_input_validation(client) -> None:
    assert client.post("/api/v1/auth/login", json={"email": "a@b.c"}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": "a@b.c", "password": "x" * 129}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": "a@b.c", "password": "p", "role": "admin"}).status_code == 422


def test_cancel_twice_is_invalid_transition(client, student_a) -> None:
    rid = client.post(URL, json=reservation_payload(), headers=student_a).json()["id"]
    assert client.post(f"{URL}/{rid}/cancel", headers=student_a).status_code == 200
    second = client.post(f"{URL}/{rid}/cancel", headers=student_a)
    assert second.status_code == 409 and second.json()["error"]["code"] == "INVALID_STATE_TRANSITION"
