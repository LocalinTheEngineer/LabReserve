"""Seed sample campus users and reservable resources idempotently."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone


def seed_database(conn: sqlite3.Connection) -> None:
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
