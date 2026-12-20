"""Concurrency proof script (Week 6): fires 20 parallel requests for the same slot."""

from __future__ import annotations

import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.clock import FixedClock  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import connect  # noqa: E402
from app.domain import ConflictError  # noqa: E402
from app.metrics import MetricsRegistry  # noqa: E402
from app.migrator import apply_migrations  # noqa: E402
from app.seed import seed_database  # noqa: E402
from app.service import ReservationService  # noqa: E402


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="labreserve_conc_"))
    db_path = tmp_dir / "race_test.db"

    base_now = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)
    start = base_now + timedelta(hours=1)
    end = start + timedelta(hours=1)

    init_conn = connect(db_path)
    apply_migrations(init_conn)
    seed_database(init_conn)
    # Add 20 distinct student users so max-active limit does not mask overlap prevention
    now_iso = base_now.isoformat()
    for i in range(1, 21):
        init_conn.execute(
            """
            INSERT OR IGNORE INTO users (student_no, full_name, email, role, created_at)
            VALUES (?, ?, ?, 'student', ?);
            """,
            (f"202610{i:02d}", f"Race User {i}", f"race{i}@example.edu.tr", now_iso),
        )
    user_ids = [
        row["id"]
        for row in init_conn.execute(
            "SELECT id FROM users WHERE student_no LIKE '202610%' ORDER BY id ASC;"
        ).fetchall()
    ]
    init_conn.close()

    barrier = threading.Barrier(len(user_ids))
    results: list[str] = []
    lock = threading.Lock()
    settings = Settings(db_path=db_path)
    metrics = MetricsRegistry()

    def worker(uid: int) -> None:
        conn = connect(db_path)
        svc = ReservationService(conn=conn, settings=settings, clock=FixedClock(base_now), metrics=metrics)
        barrier.wait()
        try:
            svc.create_reservation(
                user_id=uid,
                resource_id=1,
                start_time=start,
                end_time=end,
                purpose="Concurrency Race Demo",
            )
            outcome = "201_CREATED"
        except ConflictError as exc:
            outcome = f"409_{exc.code}"
        finally:
            conn.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(uid,)) for uid in user_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    created = results.count("201_CREATED")
    conflicts = sum(1 for r in results if r.startswith("409_"))
    print(f"Total parallel requests : {len(results)}")
    print(f"Created (201)           : {created}")
    print(f"Rejected conflict (409) : {conflicts}")
    print(f"Invariant satisfied     : {created == 1 and conflicts == len(results) - 1}")
    print(f"Temp DB path            : {db_path}")


if __name__ == "__main__":
    main()
