"""FastAPI application entry point for LabReserve."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import __version__
from app.clock import Clock, SystemClock
from app.config import Settings, get_settings
from app.db import connect
from app.domain import DomainError
from app.logging_utils import configure_logging, correlation_id_ctx, log_event
from app.metrics import MetricsRegistry
from app.migrator import apply_migrations, get_applied_versions
from app.repository import ReservationRepository
from app.seed import seed_database
from app.service import ReservationService


class ReservationCreateRequest(BaseModel):
    user_id: int = Field(..., ge=1)
    resource_id: int = Field(..., ge=1)
    start_time: datetime
    end_time: datetime
    purpose: str = Field(default="Genel Calisma", max_length=120)


class ReservationActionRequest(BaseModel):
    actor_user_id: int = Field(..., ge=1)


def create_app(
    settings: Settings | None = None,
    clock: Clock | None = None,
    seed: bool = True,
) -> FastAPI:
    cfg = settings or get_settings()
    clk = clock or SystemClock()
    metrics = MetricsRegistry()
    logger = configure_logging()

    conn = connect(cfg.db_path)
    apply_migrations(conn)
    if seed:
        seed_database(conn)

    service = ReservationService(conn=conn, settings=cfg, clock=clk, metrics=metrics)
    repo = ReservationRepository(conn)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        log_event(
            logger,
            "app.startup",
            version=__version__,
            db_path=str(cfg.db_path),
            migrations=get_applied_versions(conn),
        )
        yield
        conn.close()
        log_event(logger, "app.shutdown")

    app = FastAPI(
        title="LabReserve API",
        version=__version__,
        description="Kampus Oda ve Ekipman Rezervasyon Sistemi (Yazilim Muhendisligi 1555032)",
        lifespan=lifespan,
    )

    app.state.conn = conn
    app.state.settings = cfg
    app.state.metrics = metrics
    app.state.service = service
    app.state.clock = clk

    @app.middleware("http")
    async def observability_middleware(request: Request, call_next):
        corr_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_ctx.set(corr_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            latency_ms = (time.perf_counter() - start) * 1000.0
            metrics.record_request(request.url.path, 500, latency_ms)
            log_event(
                logger,
                "http.unhandled_error",
                method=request.method,
                path=request.url.path,
                latency_ms=round(latency_ms, 3),
            )
            correlation_id_ctx.reset(token)
            raise

        latency_ms = (time.perf_counter() - start) * 1000.0
        route = request.scope.get("route")
        route_key = f"{request.method} {getattr(route, 'path', request.url.path)}"
        metrics.record_request(route_key, response.status_code, latency_ms)
        response.headers["X-Correlation-ID"] = corr_id
        log_event(
            logger,
            "http.request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=round(latency_ms, 3),
        )
        correlation_id_ctx.reset(token)
        return response

    @app.exception_handler(DomainError)
    async def domain_error_handler(_request: Request, exc: DomainError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "schema_versions": get_applied_versions(conn),
            "feature_flags": {
                "enable_auto_expire": cfg.enable_auto_expire,
                "enable_purpose_field": cfg.enable_purpose_field,
            },
        }

    @app.get("/metrics")
    def get_metrics() -> dict[str, Any]:
        snap = metrics.snapshot().to_dict()
        snap["slo_targets"] = {
            "availability_ratio_min": cfg.slo_availability_target,
            "p95_latency_ms_max": cfg.slo_p95_latency_ms,
        }
        return snap

    @app.get("/api/v1/resources")
    def list_resources(active_only: bool = Query(default=True)) -> list[dict[str, Any]]:
        return repo.list_resources(active_only=active_only)

    @app.get("/api/v1/users")
    def list_users() -> list[dict[str, Any]]:
        return repo.list_users()

    @app.get("/api/v1/reservations")
    def list_reservations(
        user_id: int | None = Query(default=None, ge=1),
        resource_id: int | None = Query(default=None, ge=1),
    ) -> list[dict[str, Any]]:
        return repo.list_reservations(user_id=user_id, resource_id=resource_id)

    @app.post("/api/v1/reservations")
    def create_reservation(
        payload: ReservationCreateRequest,
        response: Response,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> dict[str, Any]:
        body, status_code, is_replay = service.create_reservation(
            user_id=payload.user_id,
            resource_id=payload.resource_id,
            start_time=payload.start_time,
            end_time=payload.end_time,
            purpose=payload.purpose if cfg.enable_purpose_field else "Genel Calisma",
            idempotency_key=idempotency_key,
        )
        response.status_code = status_code
        response.headers["X-Idempotent-Replay"] = "true" if is_replay else "false"
        return body

    @app.post("/api/v1/reservations/{reservation_id}/cancel")
    def cancel_reservation(
        reservation_id: int, payload: ReservationActionRequest
    ) -> dict[str, Any]:
        # Note: Ownership/RBAC/IDOR enforcement is planned on Member B's auth branch (Week 9).
        return service.cancel_reservation(
            reservation_id=reservation_id,
            actor_user_id=payload.actor_user_id,
        )

    @app.post("/api/v1/reservations/{reservation_id}/check-in")
    def check_in_reservation(
        reservation_id: int, payload: ReservationActionRequest
    ) -> dict[str, Any]:
        return service.check_in(
            reservation_id=reservation_id,
            actor_user_id=payload.actor_user_id,
        )

    @app.post("/api/v1/maintenance/expire-overdue")
    def expire_overdue() -> dict[str, Any]:
        expired = service.run_auto_expire()
        return {"enabled": cfg.enable_auto_expire, "expired_count": expired}

    return app


app = create_app()
