"""Production hardening middleware: security headers and rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("security")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds defensive response headers.

    Nginx sets these for the SPA, but the API must set its own so they apply
    when the backend is reached directly (internal calls, agents, or a
    misconfigured proxy).
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Cache-Control", "no-store" if request.url.path.startswith("/api") else "public"
        )
        if settings.ENVIRONMENT == "production":
            # Only meaningful over TLS; harmless otherwise.
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window rate limiting on sensitive endpoints.

    Login and agent enrollment are the endpoints worth protecting: both accept
    a secret and are the natural targets for brute force. Event ingestion gets a
    much higher ceiling because a busy workstation legitimately posts often.

    In-process counters are appropriate for a single-backend deployment of this
    size; a multi-instance deployment would move this to Redis.
    """

    # path prefix -> (max requests, window seconds)
    LIMITS: dict[str, tuple[int, int]] = {
        "/api/v1/auth/login": (10, 60),
        "/api/v1/auth/refresh": (30, 60),
        "/api/v1/agent/enroll": (10, 60),
        "/api/v1/agent/events": (600, 60),
    }

    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _limit_for(self, path: str) -> tuple[int, int] | None:
        for prefix, limit in self.LIMITS.items():
            if path.startswith(prefix):
                return limit
        return None

    @staticmethod
    def _client_key(request: Request) -> str:
        # Honour the proxy header, since the backend sits behind Nginx.
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next):
        limit = self._limit_for(request.url.path)
        if limit is None:
            return await call_next(request)

        max_requests, window = limit
        key = (self._client_key(request), request.url.path)
        now = time.monotonic()

        bucket = self._hits[key]
        while bucket and bucket[0] <= now - window:
            bucket.popleft()

        if len(bucket) >= max_requests:
            retry_after = int(window - (now - bucket[0])) + 1
            logger.warning(
                "Rate limit exceeded for %s on %s", key[0], request.url.path
            )
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many requests. Please try again shortly."},
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)
        return await call_next(request)
