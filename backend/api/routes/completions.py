"""NeuroRoute — OpenAI-compatible /v1/chat/completions endpoint.

Drop-in replacement for OpenAI chat completions: any SDK/app works by changing
base_url to http://localhost:8000/v1. Returns NeuroRoute metadata in both
X-NeuroRoute-* headers and response extension fields. Supports SSE streaming.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from backend.api.deps import (
    generate_request_id,
    get_app_state,
    require_api_key,
    resolve_caller_owner,
)
from backend.api.routes.route import MAX_MESSAGES_TOTAL_CHARS, MAX_QUERY_CHARS
from backend.core.types import (
    ChatCompletionChoice,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    UsageStats,
)

router = APIRouter()


@router.post("/v1/chat/completions", response_model=None)
async def chat_completions(
    req: ChatCompletionRequest,
    request: Request,
    caller_ns: Annotated[str | None, Depends(require_api_key)] = None,
) -> Any:
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    total_chars = 0
    for msg in req.messages:
        c = msg.content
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
    if isinstance(last_msg.content, list):
        query_text = " ".join(
            str(part.get("text", ""))
            for part in last_msg.content
            if isinstance(part, dict) and part.get("type") == "text"
        ).strip()
    else:
        query_text = str(last_msg.content).strip()

    if not query_text:
        raise HTTPException(status_code=400, detail="Empty prompt")
    if len(query_text) > MAX_QUERY_CHARS:
        raise HTTPException(
            status_code=413, detail=f"Query exceeds max length ({MAX_QUERY_CHARS} chars)"
        )

    state = get_app_state()
    req_id = generate_request_id()
    owner_ns, _ = resolve_caller_owner(request)
    policy = req.x_neuroroute_policy or state.policy

    receipt = await state.orchestrator.handle(
        query=query_text,
        request_id=req_id,
        budget=req.x_neuroroute_budget,
        policy=policy,
        messages=[m.model_dump() for m in req.messages],
        cache_namespace=caller_ns or owner_ns,
    )
    await state.repo.save_receipt(receipt, owner_ns=owner_ns)

    template_used = receipt.plans[-1].template_id if receipt.plans else "unknown"
    conf_val = receipt.confidence.final if receipt.confidence else 0.0
    headers = {
        "X-NeuroRoute-Receipt-Id": receipt.request_id,
        "X-NeuroRoute-Shadow-Cost": f"{receipt.totals.shadow_cost:.8f}",
        "X-NeuroRoute-Latency-Ms": f"{receipt.totals.latency_ms:.2f}",
        "X-NeuroRoute-Confidence": f"{conf_val:.4f}",
        "X-NeuroRoute-Template": template_used,
    }

    answer = receipt.answer or ""
    if req.stream:

        async def _stream_tokens() -> AsyncIterator[str]:
            chunk_id = f"chatcmpl-{receipt.request_id}"
            created = int(time.time())
            # Stream words/chunks smoothly in OpenAI delta format
            words = answer.split(" ")
            for i, word in enumerate(words):
                tok = word if i == 0 else f" {word}"
                payload = {
                    "id": chunk_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": req.model,
                    "choices": [{"index": 0, "delta": {"content": tok}, "finish_reason": None}],
                }
                yield f"data: {json.dumps(payload)}\n\n"
            final_payload = {
                "id": chunk_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": req.model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
            yield f"data: {json.dumps(final_payload)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(_stream_tokens(), media_type="text/event-stream", headers=headers)

    resp_obj = ChatCompletionResponse(
        id=f"chatcmpl-{receipt.request_id}",
        model=req.model,
        choices=[
            ChatCompletionChoice(
                index=0,
                message=ChatMessage(role="assistant", content=answer),
                finish_reason="stop",
            )
        ],
        usage=UsageStats(
            prompt_tokens=receipt.totals.tokens_in,
            completion_tokens=receipt.totals.tokens_out,
            total_tokens=receipt.totals.tokens_in + receipt.totals.tokens_out,
        ),
        x_neuroroute_receipt_id=receipt.request_id,
        x_neuroroute_shadow_cost=receipt.totals.shadow_cost,
        x_neuroroute_confidence=conf_val,
        x_neuroroute_template=template_used,
    )
    return JSONResponse(content=resp_obj.model_dump(), headers=headers)
