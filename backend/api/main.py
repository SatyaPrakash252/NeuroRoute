"""NeuroRoute — FastAPI application entrypoint."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.deps import get_app_state, require_api_key
from backend.api.middleware.rate_limit import RateLimitAndSizeMiddleware
from backend.api.routes import bench, completions, feedback, health, policy, route, stream, upload
from backend.core.config import Settings, get_settings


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

    origins = cfg.cors_origins_list
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=bool(origins),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-API-Key", "X-Request-ID"],
    )
    app.add_middleware(
        RateLimitAndSizeMiddleware,
        rpm=cfg.neuroroute_rate_limit_rpm,
        daily_cap=cfg.neuroroute_daily_request_cap,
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
