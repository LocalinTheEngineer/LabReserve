"""Seed sample campus users and reservable resources idempotently."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone

from app.security import hash_password

# Demo credentials for local development and the course demo video ONLY.
# Passwords are hashed (PBKDF2) before storage; set LABRESERVE_SEED_DEMO_PASSWORDS=false
# in any shared/production deployment (see docs/owasp_wstg_checklist.md).
DEMO_PASSWORDS = {
    "ogrenci.a@example.edu.tr": "OgrenciA!2027",
    "ogrenci.b@example.edu.tr": "OgrenciB!2027",
    "admin@example.edu.tr": "AdminLab!2027",
}


def _seed_demo_passwords(conn: sqlite3.Connection, iterations: int) -> None:
    cols = conn.execute("PRAGMA table_info(users);").fetchall()
    if not any(col["name"] == "password_hash" for col in cols):
        return  # Schema older than v003: nothing to do (backward compatible).
    for email, password in DEMO_PASSWORDS.items():
        row = conn.execute(
            "SELECT id FROM users WHERE email = ? AND password_hash IS NULL;", (email,)
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?;",
                (hash_password(password, iterations=iterations), row["id"]),
            )


def seed_database(conn: sqlite3.Connection, password_iterations: int | None = None) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    sample_users = [
        ("20260001", "Ogrenci A", "ogrenci.a@example.edu.tr", "student"),
        ("20260002", "Ogrenci B", "ogrenci.b@example.edu.tr", "student"),
        ("20260099", "Lab Sorumlusu", "admin@example.edu.tr", "admin"),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO users (student_no, full_name, email, role, created_at)
        VALUES (?, ?, ?, ?, ?);
        """,
        [(s, n, e, r, now_iso) for s, n, e, r in sample_users],
    )

    sample_resources = [
        ("LAB-101", "Yazilim Muhendisligi Lab 101", "room", 24),
        ("ROOM-204", "Sessiz Calisma Odasi 204", "room", 6),
        ("EQ-PROJ-1", "Tasinabilir Projektor 01", "equipment", 1),
        ("EQ-RASPI-3", "Raspberry Pi 5 Geliştirme Kiti 03", "equipment", 1),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO resources (code, name, resource_type, capacity, is_active, created_at)
        VALUES (?, ?, ?, ?, 1, ?);
        """,
        [(c, n, t, cap, now_iso) for c, n, t, cap in sample_resources],
    )

    if os.getenv("LABRESERVE_SEED_DEMO_PASSWORDS", "true").strip().lower() in {"1", "true", "yes", "on"}:
        iterations = password_iterations or int(os.getenv("LABRESERVE_PBKDF2_ITERATIONS", "600000"))
        _seed_demo_passwords(conn, iterations)
