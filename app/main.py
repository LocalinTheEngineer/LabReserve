"""FastAPI application entry point for LabReserve."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from app import __version__
from app.auth_service import AuthService, public_user
from app.clock import Clock, SystemClock
from app.config import Settings, get_settings
from app.db import connect
from app.domain import DomainError, ForbiddenError, TooManyRequestsError
from app.logging_utils import configure_logging, correlation_id_ctx, log_event
from app.metrics import MetricsRegistry
from app.migrator import apply_migrations, get_applied_versions
from app.repository import ReservationRepository
from app.security import MAX_PASSWORD_LENGTH
from app.seed import seed_database
from app.service import ReservationService

STATIC_DIR = Path(__file__).resolve().parent / "static"

# Strict CSP for the app/UI. Swagger (/docs, /redoc) loads assets from a CDN, so it is exempt.
CSP_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
CSP_EXEMPT_PREFIXES = ("/docs", "/redoc", "/openapi.json")


class ReservationCreateRequest(BaseModel):
    # extra="forbid": rejects mass-assignment attempts such as {"status": "checked_in"}.
    model_config = ConfigDict(extra="forbid")

    # Optional since Week 9: the owner defaults to the authenticated user.
    # Only an admin may set a different user_id (otherwise 403).
    user_id: int | None = Field(default=None, ge=1)
    resource_id: int = Field(..., ge=1)
    start_time: datetime
    end_time: datetime
    purpose: str = Field(default="Genel Calisma", max_length=120)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LENGTH)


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
        seed_database(conn, password_iterations=cfg.password_hash_iterations)

    service = ReservationService(conn=conn, settings=cfg, clock=clk, metrics=metrics)
    auth = AuthService(conn=conn, settings=cfg, clock=clk, metrics=metrics)
    repo = ReservationRepository(conn)
    bearer_scheme = HTTPBearer(auto_error=False, description="POST /api/v1/auth/login ile alinan token")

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
    app.state.auth = auth
    app.state.clock = clk

    # ------------------------------------------------------------------
    # Auth dependencies (Week 9 - Member B)
    # ------------------------------------------------------------------
    def current_user(
        creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> dict[str, Any]:
        return auth.resolve_token(creds.credentials if creds else None)

    def require_admin(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
        if user["role"] != "admin":
            raise ForbiddenError("ADMIN_ROLE_REQUIRED", "Bu islem yalnizca admin rolune aciktir.")
        return user

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
        if not request.url.path.startswith(CSP_EXEMPT_PREFIXES):
            response.headers.setdefault("Content-Security-Policy", CSP_POLICY)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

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
        headers: dict[str, str] = {}
        if exc.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        if isinstance(exc, TooManyRequestsError):
            headers["Retry-After"] = str(exc.retry_after_seconds)
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
            headers=headers or None,
        )

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/ui/")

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

    # ------------------------------------------------------------------
    # Authentication endpoints
    # ------------------------------------------------------------------
    @app.post("/api/v1/auth/login")
    def login(payload: LoginRequest) -> dict[str, Any]:
        return auth.login(email=payload.email, password=payload.password)

    @app.post("/api/v1/auth/logout")
    def logout(
        creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        user: dict[str, Any] = Depends(current_user),
    ) -> dict[str, Any]:
        auth.logout(token=creds.credentials, user_id=user["id"])  # type: ignore[union-attr]
        return {"status": "logged_out"}

    @app.get("/api/v1/auth/me")
    def me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
        return public_user(user)

    # ------------------------------------------------------------------
    # Resources & users
    # ------------------------------------------------------------------
    @app.get("/api/v1/resources")
    def list_resources(active_only: bool = Query(default=True)) -> list[dict[str, Any]]:
        # Public catalogue: contains no personal data.
        return repo.list_resources(active_only=active_only)

    @app.get("/api/v1/users")
    def list_users(_admin: dict[str, Any] = Depends(require_admin)) -> list[dict[str, Any]]:
        # Contains personal data (student_no, e-mail): admin only since Week 9.
        return repo.list_users()

    # ------------------------------------------------------------------
    # Reservations
    # ------------------------------------------------------------------
    @app.get("/api/v1/reservations")
    def list_reservations(
        user_id: int | None = Query(default=None, ge=1),
        resource_id: int | None = Query(default=None, ge=1),
        user: dict[str, Any] = Depends(current_user),
    ) -> list[dict[str, Any]]:
        if user["role"] != "admin":
            if user_id is not None and user_id != user["id"]:
                raise ForbiddenError(
                    "CANNOT_VIEW_OTHERS_RESERVATIONS",
                    "Baska bir kullanicinin rezervasyonlarini goruntuleyemezsiniz.",
                )
            user_id = user["id"]
        return repo.list_reservations(user_id=user_id, resource_id=resource_id)

    @app.post("/api/v1/reservations")
    def create_reservation(
        payload: ReservationCreateRequest,
        response: Response,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=128),
        user: dict[str, Any] = Depends(current_user),
    ) -> dict[str, Any]:
        owner_id = payload.user_id or user["id"]
        body, status_code, is_replay = service.create_reservation(
            user_id=owner_id,
            resource_id=payload.resource_id,
            start_time=payload.start_time,
            end_time=payload.end_time,
            purpose=payload.purpose if cfg.enable_purpose_field else "Genel Calisma",
            idempotency_key=idempotency_key,
            actor_user_id=user["id"],
        )
        response.status_code = status_code
        response.headers["X-Idempotent-Replay"] = "true" if is_replay else "false"
        return body

    @app.post("/api/v1/reservations/{reservation_id}/cancel")
    def cancel_reservation(
        reservation_id: int, user: dict[str, Any] = Depends(current_user)
    ) -> dict[str, Any]:
        # The actor is ALWAYS derived from the bearer token, never from the request body
        # (the pre-Week-9 actor_user_id body field was trivially spoofable -> IDOR).
        return service.cancel_reservation(reservation_id=reservation_id, actor_user_id=user["id"])

    @app.post("/api/v1/reservations/{reservation_id}/check-in")
    def check_in_reservation(
        reservation_id: int, user: dict[str, Any] = Depends(current_user)
    ) -> dict[str, Any]:
        return service.check_in(reservation_id=reservation_id, actor_user_id=user["id"])

    # ------------------------------------------------------------------
    # Admin-only endpoints
    # ------------------------------------------------------------------
    @app.get("/api/v1/admin/audit-logs")
    def list_audit_logs(
        limit: int = Query(default=100, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        action: str | None = Query(default=None, max_length=64),
        _admin: dict[str, Any] = Depends(require_admin),
    ) -> list[dict[str, Any]]:
        return repo.list_audit_logs(limit=limit, offset=offset, action=action)

    @app.post("/api/v1/maintenance/expire-overdue")
    def expire_overdue(_admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
        expired = service.run_auto_expire()
        return {"enabled": cfg.enable_auto_expire, "expired_count": expired}

    # ------------------------------------------------------------------
    # Web UI (Week 3 - Member B): plain HTML/CSS/JS, no build step.
    # ------------------------------------------------------------------
    app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")

    return app


app = create_app()
