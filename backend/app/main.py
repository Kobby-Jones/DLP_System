"""FastAPI application factory."""
from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings, validate_production_settings
from app.core.logging import configure_logging, get_logger
from app.core.security_middleware import RateLimitMiddleware, SecurityHeadersMiddleware

configure_logging()
logger = get_logger("app")


def _enforce_production_safety() -> None:
    """Fail fast on an insecure production configuration.

    A DLP system deployed with its default signing key and enrollment secret
    offers no real protection, so in production this is a startup error rather
    than a warning someone will scroll past.
    """
    problems = validate_production_settings(settings)
    if not problems:
        return
    if settings.ENVIRONMENT == "production":
        for p in problems:
            logger.error("Insecure production configuration: %s", p)
        raise RuntimeError(
            "Refusing to start with an insecure production configuration: "
            + "; ".join(problems)
        )
    for p in problems:
        logger.warning("Configuration warning (non-production): %s", p)


def create_app() -> FastAPI:
    _enforce_production_safety()

    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="0.2.0",
        description="ML-Based Data Loss Prevention System for Small Accounting Firms",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware)

    cors_origins = settings.cors_origins
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s -> %s (%.1fms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500, content={"detail": "Internal server error"}
        )

    @app.get("/health", tags=["health"])
    def liveness() -> dict:
        return {"status": "ok"}

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
