"""SQLite repository layer with atomic overlap and idempotency storage."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any


class ReservationRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def list_resources(self, active_only: bool = True) -> list[dict[str, Any]]:
        query = "SELECT id, code, name, resource_type, capacity, is_active FROM resources"
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY id ASC;"
        return [dict(row) for row in self.conn.execute(query).fetchall()]

    def get_resource(self, resource_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT id, code, name, resource_type, capacity, is_active FROM resources WHERE id = ?;",
            (resource_id,),
        ).fetchone()
        return dict(row) if row else None

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT id, student_no, full_name, email, role FROM users WHERE id = ?;",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_users(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT id, student_no, full_name, email, role FROM users ORDER BY id ASC;"
        ).fetchall()
        return [dict(row) for row in rows]

    def get_idempotency_record(self, key: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            """
            SELECT idempotency_key, user_id, request_hash, response_status, response_body, created_at
            FROM idempotency_keys
            WHERE idempotency_key = ?;
            """,
            (key,),
        ).fetchone()
        return dict(row) if row else None

    def save_idempotency_record(
        self,
        key: str,
        user_id: int,
        request_hash: str,
        response_status: int,
        response_body: dict[str, Any],
        created_at: datetime,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO idempotency_keys
                (idempotency_key, user_id, request_hash, response_status, response_body, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                key,
                user_id,
                request_hash,
                response_status,
                json.dumps(response_body, ensure_ascii=False),
                created_at.isoformat(),
            ),
        )

    def has_overlapping_reservation(
        self, resource_id: int, start_iso: str, end_iso: str
    ) -> dict[str, Any] | None:
        row = self.conn.execute(
            """
            SELECT id, user_id, resource_id, start_time, end_time, status
            FROM reservations
            WHERE resource_id = ?
              AND status IN ('confirmed', 'checked_in')
              AND start_time < ?
              AND end_time > ?
            LIMIT 1;
            """,
            (resource_id, end_iso, start_iso),
        ).fetchone()
        return dict(row) if row else None

    def count_active_for_user(self, user_id: int, now_iso: str) -> int:
        row = self.conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM reservations
            WHERE user_id = ?
              AND status IN ('confirmed', 'checked_in')
              AND end_time > ?;
            """,
            (user_id, now_iso),
        ).fetchone()
        return int(row["cnt"]) if row else 0

    def _has_purpose_column(self) -> bool:
        cols = self.conn.execute("PRAGMA table_info(reservations);").fetchall()
        return any(col["name"] == "purpose" for col in cols)

    def create_reservation(
        self,
        user_id: int,
        resource_id: int,
        start_iso: str,
        end_iso: str,
        now_iso: str,
        purpose: str = "Genel Calisma",
    ) -> dict[str, Any]:
        if self._has_purpose_column():
            cursor = self.conn.execute(
                """
                INSERT INTO reservations
                    (user_id, resource_id, start_time, end_time, status, purpose, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'confirmed', ?, ?, ?);
                """,
                (user_id, resource_id, start_iso, end_iso, purpose, now_iso, now_iso),
            )
        else:
            cursor = self.conn.execute(
                """
                INSERT INTO reservations
                    (user_id, resource_id, start_time, end_time, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'confirmed', ?, ?);
                """,
                (user_id, resource_id, start_iso, end_iso, now_iso, now_iso),
            )
        return self.get_reservation(int(cursor.lastrowid))  # type: ignore[return-value]

    def get_reservation(self, reservation_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM reservations WHERE id = ?;",
            (reservation_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_reservations(
        self, user_id: int | None = None, resource_id: int | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            clauses.append("user_id = ?")
            params.append(user_id)
        if resource_id is not None:
            clauses.append("resource_id = ?")
            params.append(resource_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"SELECT * FROM reservations {where_sql} ORDER BY start_time ASC;",
            tuple(params),
        ).fetchall()
        return [dict(row) for row in rows]

    def update_status(
        self,
        reservation_id: int,
        new_status: str,
        now_iso: str,
        checked_in_at: str | None = None,
    ) -> dict[str, Any]:
        if checked_in_at is not None and self._has_purpose_column():
            self.conn.execute(
                """
                UPDATE reservations
                SET status = ?, checked_in_at = ?, updated_at = ?
                WHERE id = ?;
                """,
                (new_status, checked_in_at, now_iso, reservation_id),
            )
        else:
            self.conn.execute(
                """
                UPDATE reservations
                SET status = ?, updated_at = ?
                WHERE id = ?;
                """,
                (new_status, now_iso, reservation_id),
            )
        return self.get_reservation(reservation_id)  # type: ignore[return-value]

    def expire_overdue_confirmed(self, now_iso: str) -> int:
        cursor = self.conn.execute(
            """
            UPDATE reservations
            SET status = 'expired', updated_at = ?
            WHERE status = 'confirmed' AND end_time <= ?;
            """,
            (now_iso, now_iso),
        )
        return cursor.rowcount

    def record_audit(
        self,
        actor_user_id: int | None,
        action: str,
        entity_type: str,
        entity_id: str,
        details: dict[str, Any],
        now_iso: str,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO audit_logs
                (actor_user_id, action, entity_type, entity_id, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                actor_user_id,
                action,
                entity_type,
                entity_id,
                json.dumps(details, ensure_ascii=False),
                now_iso,
            ),
        )
