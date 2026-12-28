"""Local benchmark script (Week 11): measures real latency percentiles and SLI/SLO."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.clock import FixedClock  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


async def run_benchmark(total_requests: int = 120) -> dict:
    tmp_dir = Path(tempfile.mkdtemp(prefix="labreserve_load_"))
    db_path = tmp_dir / "bench.db"
    base_now = datetime(2027, 1, 10, 8, 0, tzinfo=timezone.utc)
    settings = Settings(db_path=db_path, max_active_reservations_per_user=1000)
    app = create_app(settings=settings, clock=FixedClock(base_now), seed=True)

    transport = httpx.ASGITransport(app=app)
    latencies_ms: list[float] = []
    status_counts: dict[str, int] = {}

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "ogrenci.a@example.edu.tr", "password": "OgrenciA!2027"},
        )
        auth_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
        for i in range(total_requests):
            t0 = time.perf_counter()
            if i % 3 == 0:
                resp = await client.get("/api/v1/resources")
            elif i % 3 == 1:
                slot_start = base_now + timedelta(hours=1 + i)
                slot_end = slot_start + timedelta(minutes=30)
                resp = await client.post(
                    "/api/v1/reservations",
                    json={
                        "user_id": 1,
                        "resource_id": 1,
                        "start_time": slot_start.isoformat(),
                        "end_time": slot_end.isoformat(),
                        "purpose": f"Load test #{i}",
                    },
                    headers={**auth_headers, "Idempotency-Key": f"load-key-{i}"},
                )
            else:
                # Deliberate idempotent replay of previous write
                slot_start = base_now + timedelta(hours=i)
                slot_end = slot_start + timedelta(minutes=30)
                resp = await client.post(
                    "/api/v1/reservations",
                    json={
                        "user_id": 1,
                        "resource_id": 1,
                        "start_time": slot_start.isoformat(),
                        "end_time": slot_end.isoformat(),
                        "purpose": f"Load test #{i - 1}",
                    },
                    headers={**auth_headers, "Idempotency-Key": f"load-key-{i - 1}"},
                )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)
            key = str(resp.status_code)
            status_counts[key] = status_counts.get(key, 0) + 1

        metrics_resp = await client.get("/metrics")
        metrics_data = metrics_resp.json()

    app.state.conn.close()
    result = {
        "workload_requests": total_requests,
        "status_counts": status_counts,
        "server_metrics": metrics_data,
        "environment": "Local in-process ASGI (httpx.ASGITransport) + SQLite WAL",
    }
    out_file = ROOT / "data" / "benchmark_results.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def main() -> None:
    res = asyncio.run(run_benchmark(120))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
