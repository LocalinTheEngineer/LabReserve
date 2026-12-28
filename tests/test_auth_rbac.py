"""Authentication, RBAC and ownership (IDOR) tests - Week 9 (Member B)."""

from __future__ import annotations

from datetime import timedelta

from conftest import ADMIN, STUDENT_A, STUDENT_B, login, reservation_payload


# ---------------------------------------------------------------- authentication
def test_login_success_returns_token_and_public_user(client) -> None:
    resp = client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": STUDENT_A[1]})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert len(body["access_token"]) >= 40
    assert body["user"] == {
        "id": 1,
        "student_no": "20260001",
        "full_name": "Ogrenci A",
        "email": STUDENT_A[0],
        "role": "student",
    }
    assert "password_hash" not in resp.text


def test_login_email_is_case_insensitive(client) -> None:
    resp = client.post("/api/v1/auth/login", json={"email": "  OGRENCI.A@Example.edu.tr ", "password": STUDENT_A[1]})
    assert resp.status_code == 200


def test_wrong_password_and_unknown_email_give_identical_generic_401(client) -> None:
    r1 = client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": "yanlis-sifre"})
    r2 = client.post("/api/v1/auth/login", json={"email": "yok@example.edu.tr", "password": "yanlis-sifre"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()  # no user enumeration
    assert r1.headers["WWW-Authenticate"] == "Bearer"


def test_passwords_are_stored_hashed_never_plaintext(app) -> None:
    rows = app.state.conn.execute("SELECT email, password_hash FROM users;").fetchall()
    plain = {STUDENT_A[0]: STUDENT_A[1], STUDENT_B[0]: STUDENT_B[1], ADMIN[0]: ADMIN[1]}
    hashes = set()
    for row in rows:
        assert row["password_hash"].startswith("pbkdf2_sha256$")
        assert plain[row["email"]] not in row["password_hash"]
        hashes.add(row["password_hash"])
    assert len(hashes) == len(rows)  # unique salt per user


def test_session_tokens_are_stored_hashed(app, client) -> None:
    headers = login(client, STUDENT_A)
    raw_token = headers["Authorization"].split()[1]
    stored = [r["token_hash"] for r in app.state.conn.execute("SELECT token_hash FROM auth_sessions;")]
    assert raw_token not in stored
    assert all(len(h) == 64 for h in stored)


def test_protected_endpoint_requires_token(client) -> None:
    assert client.get("/api/v1/reservations").status_code == 401
    assert client.post("/api/v1/reservations", json=reservation_payload()).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer sahte-token"}).status_code == 401


def test_me_returns_current_user(client, student_b) -> None:
    resp = client.get("/api/v1/auth/me", headers=student_b)
    assert resp.status_code == 200 and resp.json()["id"] == 2


def test_logout_revokes_token(client, student_a) -> None:
    assert client.post("/api/v1/auth/logout", headers=student_a).status_code == 200
    resp = client.get("/api/v1/auth/me", headers=student_a)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_OR_EXPIRED_TOKEN"


def test_token_expires_after_ttl(client, clock, student_a) -> None:
    assert client.get("/api/v1/auth/me", headers=student_a).status_code == 200
    clock.advance(timedelta(minutes=59))
    assert client.get("/api/v1/auth/me", headers=student_a).status_code == 200
    clock.advance(timedelta(minutes=2))  # TTL = 60 min in the fixture
    assert client.get("/api/v1/auth/me", headers=student_a).status_code == 401


def test_bruteforce_lockout_after_five_failures(client, clock) -> None:
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": "x"})
        assert r.status_code == 401
    locked = client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": STUDENT_A[1]})
    assert locked.status_code == 429
    assert int(locked.headers["Retry-After"]) > 0
    clock.advance(timedelta(minutes=16))
    assert client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": STUDENT_A[1]}).status_code == 200


def test_successful_login_resets_failure_counter(client) -> None:
    for _ in range(4):
        client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": "x"})
    login(client, STUDENT_A)
    for _ in range(4):
        assert client.post("/api/v1/auth/login", json={"email": STUDENT_A[0], "password": "x"}).status_code == 401


# ---------------------------------------------------------------- RBAC
def test_audit_logs_admin_only(client, student_a, admin) -> None:
    assert client.get("/api/v1/admin/audit-logs").status_code == 401
    denied = client.get("/api/v1/admin/audit-logs", headers=student_a)
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "ADMIN_ROLE_REQUIRED"
    ok = client.get("/api/v1/admin/audit-logs", headers=admin)
    assert ok.status_code == 200
    actions = {row["action"] for row in ok.json()}
    assert {"auth.login_success"} <= actions


def test_users_list_admin_only(client, student_a, admin) -> None:
    assert client.get("/api/v1/users", headers=student_a).status_code == 403
    resp = client.get("/api/v1/users", headers=admin)
    assert resp.status_code == 200 and len(resp.json()) == 3
    assert "password_hash" not in resp.text


def test_maintenance_endpoint_admin_only(client, student_a, admin) -> None:
    assert client.post("/api/v1/maintenance/expire-overdue", headers=student_a).status_code == 403
    assert client.post("/api/v1/maintenance/expire-overdue", headers=admin).status_code == 200


# ---------------------------------------------------------------- ownership / IDOR
def _create(client, headers, **kw) -> dict:
    resp = client.post("/api/v1/reservations", json=reservation_payload(**kw), headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_student_cannot_cancel_another_users_reservation(client, student_a, student_b) -> None:
    res = _create(client, student_a)
    resp = client.post(f"/api/v1/reservations/{res['id']}/cancel", headers=student_b)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "NOT_RESERVATION_OWNER"
    mine = client.get("/api/v1/reservations", headers=student_a).json()
    assert mine[0]["status"] == "confirmed"  # unchanged


def test_student_cannot_check_in_another_users_reservation(client, student_a, student_b) -> None:
    res = _create(client, student_a)
    resp = client.post(f"/api/v1/reservations/{res['id']}/check-in", headers=student_b)
    assert resp.status_code == 403


def test_spoofed_actor_in_body_is_ignored(client, student_a, student_b) -> None:
    """Pre-Week-9 API trusted body.actor_user_id; now the token is the only source of identity."""
    res = _create(client, student_a)
    resp = client.post(
        f"/api/v1/reservations/{res['id']}/cancel", json={"actor_user_id": 1}, headers=student_b
    )
    assert resp.status_code == 403


def test_owner_can_cancel_and_check_in(client, student_a) -> None:
    r1 = _create(client, student_a, hours_from_now=1)
    r2 = _create(client, student_a, hours_from_now=3)
    assert client.post(f"/api/v1/reservations/{r1['id']}/cancel", headers=student_a).json()["status"] == "cancelled"
    assert client.post(f"/api/v1/reservations/{r2['id']}/check-in", headers=student_a).json()["status"] == "checked_in"


def test_admin_can_cancel_any_reservation(client, student_a, admin) -> None:
    res = _create(client, student_a)
    resp = client.post(f"/api/v1/reservations/{res['id']}/cancel", headers=admin)
    assert resp.status_code == 200 and resp.json()["status"] == "cancelled"


def test_denied_attempt_is_written_to_audit_log(client, student_a, student_b, admin) -> None:
    res = _create(client, student_a)
    client.post(f"/api/v1/reservations/{res['id']}/cancel", headers=student_b)
    logs = client.get("/api/v1/admin/audit-logs?action=authz.denied", headers=admin).json()
    assert len(logs) == 1
    assert logs[0]["actor_user_id"] == 2
    assert logs[0]["entity_id"] == str(res["id"])
    assert logs[0]["details"]["reason"] == "NOT_RESERVATION_OWNER"


def test_student_sees_only_own_reservations(client, student_a, student_b, admin) -> None:
    _create(client, student_a, hours_from_now=1)
    _create(client, student_b, hours_from_now=1, resource_id=2)
    a_list = client.get("/api/v1/reservations", headers=student_a).json()
    assert {r["user_id"] for r in a_list} == {1}
    assert client.get("/api/v1/reservations?user_id=2", headers=student_a).status_code == 403
    assert len(client.get("/api/v1/reservations", headers=admin).json()) == 2


def test_student_cannot_create_for_another_user_but_admin_can(client, student_a, admin) -> None:
    resp = client.post("/api/v1/reservations", json=reservation_payload(user_id=2), headers=student_a)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "CANNOT_RESERVE_FOR_OTHER_USER"
    ok = client.post("/api/v1/reservations", json=reservation_payload(user_id=2), headers=admin)
    assert ok.status_code == 201 and ok.json()["user_id"] == 2


def test_nonexistent_reservation_returns_404(client, student_a) -> None:
    assert client.post("/api/v1/reservations/9999/cancel", headers=student_a).status_code == 404
