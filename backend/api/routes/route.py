"""NeuroRoute — Native /api/route endpoint returning full trace + RouteReceipt."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_app_state, require_api_key
from backend.core.planner import TEMPLATE_ORDER
from backend.core.types import RouteRequest, RouteResponse, SSENodeEvent

router = APIRouter()

MAX_QUERY_CHARS = 16000


@router.post("/api/route", response_model=RouteResponse)
async def route_query(
    req: RouteRequest,
    caller_ns: Annotated[str | None, Depends(require_api_key)] = None,
) -> RouteResponse:
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    # Extract latest user message text
    last_msg = req.messages[-1]
    raw_content = last_msg.get("content", "")
    if isinstance(raw_content, list):
        query_text = " ".join(
            str(part.get("text", ""))
            for part in raw_content
            if isinstance(part, dict) and part.get("type") == "text"
        ).strip()
    else:
        query_text = str(raw_content).strip()

    if not query_text:
        raise HTTPException(status_code=400, detail="Empty query text")
    if len(query_text) > MAX_QUERY_CHARS:
        raise HTTPException(
            status_code=413, detail=f"Query exceeds max length ({MAX_QUERY_CHARS} chars)"
        )

    if req.force_template is not None and req.force_template not in TEMPLATE_ORDER:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid force_template: {req.force_template}. Must be one of {TEMPLATE_ORDER}",
        )

    state = get_app_state()
    req_id = req.request_id or uuid.uuid4().hex[:16]
    policy = req.policy or state.policy
    queue = state.get_sse_queue(req_id)

    async def _emit(event: SSENodeEvent) -> None:
        if not queue.full():
            await queue.put(event)

    try:
        receipt = await state.orchestrator.handle(
            query=query_text,
            request_id=req_id,
            budget=req.budget,
            policy=policy,
            messages=req.messages,
            event_callback=_emit,
            cache_namespace=caller_ns or "global",
            force_template=req.force_template,
            replay=req.replay,
        )
    finally:
        await _emit(SSENodeEvent(event_type="done", request_id=req_id, data={}))

    await state.repo.save_receipt(receipt)

    primary_model = "neuroroute-auto"
    for nr in receipt.node_results:
        if nr.model_id:
            primary_model = nr.model_id
            break

    return RouteResponse(
        request_id=receipt.request_id,
        answer=receipt.answer or "",
        receipt=receipt,
        model=primary_model,
    )


@router.get("/api/receipts")
async def list_receipts(limit: int = 20) -> list[dict[str, Any]]:
    state = get_app_state()
    return await state.repo.list_recent_receipts(limit=min(limit, 100))


@router.get("/api/receipts/{request_id}", response_model=RouteResponse)
async def get_receipt_by_id(request_id: str) -> RouteResponse:
    state = get_app_state()
    receipt = await state.repo.get_receipt(request_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail="Receipt not found")
    primary_model = "neuroroute-auto"
    for nr in receipt.node_results:
        if nr.model_id:
            primary_model = nr.model_id
            break
    return RouteResponse(
        request_id=receipt.request_id,
        answer=receipt.answer or "",
        receipt=receipt,
        model=primary_model,
    )
