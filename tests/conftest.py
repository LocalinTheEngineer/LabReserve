"""Shared pytest fixtures (Member B).

Environment variables are set BEFORE any ``app`` import so that:
- importing ``app.main`` never touches the real ``data/labreserve.db``;
- PBKDF2 uses a low iteration count in tests only (speed). Production default stays 600,000.
"""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("LABRESERVE_PBKDF2_ITERATIONS", "1000")
os.environ.setdefault("LABRESERVE_DB_PATH", str(Path(tempfile.mkdtemp(prefix="labreserve_pytest_")) / "import.db"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.clock import FixedClock  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

BASE_NOW = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)

STUDENT_A = ("ogrenci.a@example.edu.tr", "OgrenciA!2027")  # user id 1
STUDENT_B = ("ogrenci.b@example.edu.tr", "OgrenciB!2027")  # user id 2
ADMIN = ("admin@example.edu.tr", "AdminLab!2027")  # user id 3


@pytest.fixture()
def clock() -> FixedClock:
    return FixedClock(BASE_NOW)


@pytest.fixture()
def app(tmp_path: Path, clock: FixedClock):
    settings = Settings(
        db_path=tmp_path / "api.db",
        password_hash_iterations=1000,
        login_max_failures=5,
        login_lockout_minutes=15,
        session_ttl_minutes=60,
    )
    application = create_app(settings=settings, clock=clock, seed=True)
    yield application
    application.state.conn.close()


@pytest.fixture()
def client(app) -> TestClient:
    return TestClient(app)


def login(client: TestClient, creds: tuple[str, str]) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": creds[0], "password": creds[1]})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture()
def student_a(client) -> dict[str, str]:
    return login(client, STUDENT_A)


@pytest.fixture()
def student_b(client) -> dict[str, str]:
    return login(client, STUDENT_B)


@pytest.fixture()
def admin(client) -> dict[str, str]:
    return login(client, ADMIN)


def reservation_payload(hours_from_now: int = 1, minutes: int = 60, resource_id: int = 1, **extra) -> dict:
    from datetime import timedelta

    start = BASE_NOW + timedelta(hours=hours_from_now)
    end = start + timedelta(minutes=minutes)
    body = {"resource_id": resource_id, "start_time": start.isoformat(), "end_time": end.isoformat()}
    body.update(extra)
    return body
