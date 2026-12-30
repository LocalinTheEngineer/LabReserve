"""Week 12 evidence script: per-task time and memory allocation comparison."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
import tracemalloc
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.clock import FixedClock  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


async def measure_task(label: str, iterations: int, coro_fn) -> dict:
    tracemalloc.start()
    t0 = time.perf_counter()
    for i in range(iterations):
        await coro_fn(i)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _current, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "task": label,
        "iterations": iterations,
        "total_ms": round(elapsed_ms, 3),
        "avg_ms_per_task": round(elapsed_ms / iterations, 3),
        "peak_memory_kb": round(peak_bytes / 1024.0, 2),
    }


async def run_resource_comparison() -> dict:
    tmp_dir = Path(tempfile.mkdtemp(prefix="labreserve_res_"))
    db_path = tmp_dir / "resource.db"
    base_now = datetime(2027, 1, 10, 8, 0, tzinfo=timezone.utc)
    settings = Settings(db_path=db_path, max_active_reservations_per_user=1000)
    app = create_app(settings=settings, clock=FixedClock(base_now), seed=True)
    transport = httpx.ASGITransport(app=app)
    iterations = 50

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "ogrenci.a@example.edu.tr", "password": "OgrenciA!2027"},
        )
        auth_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

        read_res = await measure_task(
            "GET /api/v1/resources",
            iterations,
            lambda _i: client.get("/api/v1/resources"),
        )

        async def create_new(i: int):
            s = base_now + timedelta(hours=1 + i)
            e = s + timedelta(minutes=30)
            return await client.post(
                "/api/v1/reservations",
                json={
                    "user_id": 1,
                    "resource_id": 1,
                    "start_time": s.isoformat(),
                    "end_time": e.isoformat(),
                    "purpose": f"Resource check #{i}",
                },
                headers={**auth_headers, "Idempotency-Key": f"res-new-{i}"},
            )

        write_res = await measure_task("POST /api/v1/reservations (new write)", iterations, create_new)

        s0 = base_now + timedelta(hours=1)
        e0 = s0 + timedelta(minutes=30)

        async def replay_existing(_i: int):
            return await client.post(
                "/api/v1/reservations",
                json={
                    "user_id": 1,
                    "resource_id": 1,
                    "start_time": s0.isoformat(),
                    "end_time": e0.isoformat(),
                    "purpose": "Resource check #0",
                },
                headers={**auth_headers, "Idempotency-Key": "res-new-0"},
            )

        replay_res = await measure_task(
            "POST /api/v1/reservations (idempotent replay)", iterations, replay_existing
        )

    app.state.conn.close()
    result = {
        "environment": "Local in-process ASGI (httpx.ASGITransport) + SQLite WAL + tracemalloc",
        "note": "No unsupported environmental/carbon claims; raw local time and peak Python heap only.",
        "tasks": [read_res, write_res, replay_res],
    }
    out_path = ROOT / "data" / "resource_comparison.json"
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> None:
    print(json.dumps(asyncio.run(run_resource_comparison()), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
