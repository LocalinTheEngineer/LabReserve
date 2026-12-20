"""Idempotent SQLite schema migration runner (Week 12)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def ensure_schema_version_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """
    )


def get_applied_versions(conn: sqlite3.Connection) -> list[str]:
    ensure_schema_version_table(conn)
    rows = conn.execute(
        "SELECT version FROM schema_migrations ORDER BY version ASC;"
    ).fetchall()
    return [row["version"] for row in rows]


def apply_migrations(
    conn: sqlite3.Connection,
    migrations_dir: Path = MIGRATIONS_DIR,
    target_version: str | None = None,
) -> list[str]:
    """Apply pending .sql migrations in lexical order up to optional target_version."""
    ensure_schema_version_table(conn)
    applied = set(get_applied_versions(conn))
    newly_applied: list[str] = []

    for sql_file in sorted(migrations_dir.glob("v*.sql")):
        version = sql_file.stem
        if target_version is not None and version > target_version:
            break
        if version in applied:
            continue

        sql_script = sql_file.read_text(encoding="utf-8")
        conn.execute("BEGIN IMMEDIATE;")
        try:
            for statement in sql_script.split(";"):
                cleaned = statement.strip()
                if cleaned:
                    conn.execute(cleaned)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?);",
                (version, datetime.now(timezone.utc).isoformat()),
            )
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise
        newly_applied.append(version)

    return newly_applied
