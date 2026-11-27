"""NeuroRoute — Policy / Budget Dial endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from backend.api.deps import get_app_state
from backend.core.types import PolicyDial

router = APIRouter()


@router.get("/api/policy")
async def get_policy() -> PolicyDial:
    return get_app_state().policy


@router.post("/api/policy")
async def update_policy(policy: PolicyDial) -> dict[str, Any]:
    state = get_app_state()
    state.policy = policy
    return {"status": "updated", "policy": state.policy.model_dump()}
