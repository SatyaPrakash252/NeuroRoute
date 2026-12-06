"""NeuroRoute — FastAPI application entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from backend.api.deps import get_app_state, require_api_key
from backend.api.middleware.rate_limit import RateLimitAndSizeMiddleware
from backend.api.routes import bench, completions, feedback, health, policy, route, stream, upload
from backend.core.config import Settings, get_settings
from backend.core.pii import redact_for_log

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline defensive HTTP security headers to all API responses."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(self), geolocation=()"
        )
        resp.headers.setdefault(
            "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
        )
        return resp


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    state = get_app_state()
    await state.startup()
    try:
        yield
    finally:
        await state.shutdown()


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_app_state().settings or get_settings()
    app = FastAPI(
        title="NeuroRoute",
        description="Self-Optimizing AI Inference Gateway",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled error on %s (%s): %s",
            request.url.path,
            type(exc).__name__,
            redact_for_log(str(exc)),
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    origins = cfg.cors_origins_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=bool(origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Request-ID"],
        expose_headers=[
            "X-NeuroRoute-Receipt-Id",
            "X-NeuroRoute-Shadow-Cost",
            "X-NeuroRoute-Latency-Ms",
            "X-NeuroRoute-Confidence",
            "X-NeuroRoute-Template",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-Daily-Requests-Remaining",
            "X-Request-ID",
        ],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        RateLimitAndSizeMiddleware,
        rpm=cfg.neuroroute_rate_limit_rpm,
        daily_cap=cfg.neuroroute_daily_request_cap,
        per_ip_daily_cap=cfg.neuroroute_per_ip_daily_cap,
        trusted_proxy_count=cfg.neuroroute_trusted_proxy_count,
    )

    auth_dep = [Depends(require_api_key)]
    app.include_router(health.router)
    app.include_router(route.router, dependencies=auth_dep)
    app.include_router(completions.router, dependencies=auth_dep)
    app.include_router(stream.router, dependencies=auth_dep)
    app.include_router(feedback.router, dependencies=auth_dep)
    app.include_router(policy.router, dependencies=auth_dep)
    app.include_router(bench.router, dependencies=auth_dep)
    app.include_router(upload.router, dependencies=auth_dep)

    return app


app = create_app()
