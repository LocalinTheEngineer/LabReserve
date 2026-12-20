"""Application configuration and feature flags."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "LabReserve"
    db_path: Path = Path(os.getenv("LABRESERVE_DB_PATH", str(BASE_DIR / "data" / "labreserve.db")))
    # Resolved conflict between strict fair-use (2) and exam-week cap (4); configurable via env
    max_active_reservations_per_user: int = int(
        os.getenv("LABRESERVE_MAX_ACTIVE_PER_USER", "3")
    )
    max_reservation_duration_minutes: int = int(
        os.getenv("LABRESERVE_MAX_DURATION_MINUTES", "240")
    )
    min_reservation_duration_minutes: int = int(
        os.getenv("LABRESERVE_MIN_DURATION_MINUTES", "30")
    )
    # Feature flags (Week 10)
    enable_auto_expire: bool = _env_bool("ENABLE_AUTO_EXPIRE", True)
    enable_purpose_field: bool = _env_bool("ENABLE_PURPOSE_FIELD", True)
    # SLO targets (Week 11)
    slo_availability_target: float = 0.99
    slo_p95_latency_ms: float = 200.0


def get_settings() -> Settings:
    return Settings()
