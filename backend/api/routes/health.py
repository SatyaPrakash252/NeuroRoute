"""NeuroRoute — Health and router state endpoints."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends

from backend.api.deps import get_app_state, require_api_key

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, Any]:
    state = get_app_state()
    providers = [p.model_dump() for p in state.key_pool.get_provider_statuses()]
    return {
        "status": "ok",
        "runtime": os.environ.get("NEUROROUTE_RUNTIME_MODE", "dev"),
        "passages": len(state.retriever._passages),
        "providers": providers,
        "cache": state.cache.stats(),
        "policy": state.policy.model_dump(),
        "bandit_rounds": state.bandit.total_rounds,
    }


@router.get("/api/router/state", dependencies=[Depends(require_api_key)])
async def router_state() -> dict[str, Any]:
    state = get_app_state()
    return {
        "policy": state.policy.model_dump(),
        "bandit": state.bandit.to_state().model_dump(),
        "cache": state.cache.stats(),
        "providers": [p.model_dump() for p in state.key_pool.get_provider_statuses()],
    }
