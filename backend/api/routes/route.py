"""NeuroRoute — Native /api/route endpoint returning full trace + RouteReceipt."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.api.deps import (
    generate_request_id,
    get_app_state,
    is_valid_request_id,
    require_api_key,
    resolve_caller_owner,
    sign_share_token,
    verify_share_token,
)
from backend.core.planner import TEMPLATE_ORDER
from backend.core.types import RouteRequest, RouteResponse, SSENodeEvent

router = APIRouter()

MAX_QUERY_CHARS = 16000
MAX_MESSAGES_TOTAL_CHARS = 48000


@router.post("/api/route", response_model=RouteResponse)
async def route_query(
    req: RouteRequest,
    request: Request,
    response: Response,
    caller_ns: Annotated[str | None, Depends(require_api_key)] = None,
) -> RouteResponse:
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    # Enforce aggregate message length cap across multi-turn inputs
    total_chars = 0
    for msg in req.messages:
        c = msg.get("content", "")
        if isinstance(c, str):
            total_chars += len(c)
        elif isinstance(c, list):
            for part in c:
                if isinstance(part, dict):
                    total_chars += len(str(part.get("text", "")))
        if total_chars > MAX_MESSAGES_TOTAL_CHARS:
            raise HTTPException(
                status_code=413,
                detail=f"Messages exceed aggregate max length ({MAX_MESSAGES_TOTAL_CHARS} chars)",
            )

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
    owner_ns, _ = resolve_caller_owner(request)

    if req.request_id is not None:
        if not is_valid_request_id(req.request_id):
            raise HTTPException(
                status_code=400,
                detail="request_id must be 20-64 URL-safe characters (use crypto.randomUUID())",
            )
        existing, _existing_owner = await state.repo.get_receipt_with_owner(req.request_id)
        if existing is not None:
            raise HTTPException(status_code=409, detail="Duplicate request_id")
        if req.request_id in state.sse_owners and state.sse_owners[req.request_id] != owner_ns:
            raise HTTPException(status_code=409, detail="request_id conflict")
        req_id = req.request_id
    else:
        req_id = generate_request_id()

    state.sse_owners[req_id] = owner_ns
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
            cache_namespace=caller_ns or owner_ns,
            force_template=req.force_template,
            replay=req.replay,
        )
    finally:
        await _emit(SSENodeEvent(event_type="done", request_id=req_id, data={}))

    await state.repo.save_receipt(receipt, owner_ns=owner_ns)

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
async def list_receipts(request: Request, limit: int = 20) -> list[dict[str, Any]]:
    state = get_app_state()
    owner_ns, _ = resolve_caller_owner(request)
    return await state.repo.list_recent_receipts(limit=max(1, min(limit, 100)), owner_ns=owner_ns)


@router.get("/api/receipts/{request_id}/share")
async def get_receipt_share_token(request_id: str, request: Request) -> dict[str, str]:
    """Mint a signed capability token for sharing one's own receipt."""
    if not is_valid_request_id(request_id):
        raise HTTPException(status_code=404, detail="Receipt not found")
    state = get_app_state()
    owner_ns, _ = resolve_caller_owner(request)
    receipt, rec_owner = await state.repo.get_receipt_with_owner(request_id)
    if receipt is None or rec_owner != owner_ns:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return {"request_id": request_id, "share_token": sign_share_token(request_id)}


@router.get("/api/receipts/{request_id}", response_model=RouteResponse)
async def get_receipt_by_id(
    request_id: str, request: Request, token: str | None = None
) -> RouteResponse:
    if not is_valid_request_id(request_id):
        raise HTTPException(status_code=404, detail="Receipt not found")
    state = get_app_state()
    owner_ns, _ = resolve_caller_owner(request)
    receipt, rec_owner = await state.repo.get_receipt_with_owner(request_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail="Receipt not found")
    if rec_owner != owner_ns and not verify_share_token(request_id, token):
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
