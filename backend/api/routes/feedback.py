"""NeuroRoute — User feedback endpoint (updates contextual bandit)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from backend.api.deps import get_app_state
from backend.core.bandit import LinUCBBandit, signals_to_context
from backend.core.types import FeedbackRequest

router = APIRouter()


@router.post("/api/feedback")
async def submit_feedback(req: FeedbackRequest) -> dict[str, Any]:
    state = get_app_state()
    receipt = await state.repo.get_receipt(req.request_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail="Receipt not found")

    await state.repo.save_feedback(req.request_id, req.rating, req.comment)

    # Update bandit using user feedback as quality signal
    if receipt.plans:
        plan = receipt.plans[0]
        ctx = signals_to_context(plan.signals, state.policy)
        quality = 1.0 if req.rating == "up" else 0.0
        reward = LinUCBBandit.compute_reward(
            quality_proxy=quality,
            shadow_cost=receipt.totals.shadow_cost,
            latency_ms=receipt.totals.latency_ms,
        )
        state.bandit.update(plan.template_id, ctx, reward)
        await state.repo.save_bandit_state(state.bandit.to_state())

    return {"status": "recorded", "request_id": req.request_id, "rating": req.rating}
