"""Week 11 & Week 6 evidence script: retry storm vs idempotent backoff simulation."""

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


async def run_retry_comparison() -> dict:
    tmp_dir = Path(tempfile.mkdtemp(prefix="labreserve_retry_"))
    base_now = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)
    slot_start = base_now + timedelta(hours=2)
    slot_end = slot_start + timedelta(hours=1)
    payload = {
        "user_id": 1,
        "resource_id": 1,
        "start_time": slot_start.isoformat(),
        "end_time": slot_end.isoformat(),
        "purpose": "Retry storm comparison",
    }

    results: dict[str, dict] = {}
    for mode in ("without_idempotency_key", "with_idempotency_key"):
        db_path = tmp_dir / f"{mode}.db"
        settings = Settings(db_path=db_path)
        app = create_app(settings=settings, clock=FixedClock(base_now), seed=True)
        transport = httpx.ASGITransport(app=app)
        status_counts: dict[str, int] = {}
        replays = 0
        t0 = time.perf_counter()

        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            login_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": "ogrenci.a@example.edu.tr", "password": "OgrenciA!2027"},
            )
            auth_headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
            for attempt in range(1, 11):
                headers = {**auth_headers}
                if mode == "with_idempotency_key":
                    headers["Idempotency-Key"] = "retry-fixed-key-001"
                resp = await client.post("/api/v1/reservations", json=payload, headers=headers)
                key = str(resp.status_code)
                status_counts[key] = status_counts.get(key, 0) + 1
                if resp.headers.get("X-Idempotent-Replay") == "true":
                    replays += 1
                if mode == "with_idempotency_key":
                    # Small bounded backoff (simulated 5ms base step capped for fast local run)
                    await asyncio.sleep(min(0.005 * attempt, 0.02))

            rows_resp = await client.get("/api/v1/reservations", headers=auth_headers)
            db_row_count = len(rows_resp.json())

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        app.state.conn.close()
        results[mode] = {
            "attempts": 10,
            "status_counts": status_counts,
            "idempotent_replays": replays,
            "reservations_created_in_db": db_row_count,
            "total_elapsed_ms": round(elapsed_ms, 3),
        }

    out_path = ROOT / "data" / "retry_comparison.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return results


def main() -> None:
    res = asyncio.run(run_retry_comparison())
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
