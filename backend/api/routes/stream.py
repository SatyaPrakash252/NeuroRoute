"""NeuroRoute — SSE live node-event stream endpoint."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from backend.api.deps import get_app_state, is_valid_request_id, resolve_caller_owner

router = APIRouter()


@router.get("/api/stream/{request_id}")
async def stream_events(request_id: str, request: Request) -> EventSourceResponse:
    if not is_valid_request_id(request_id):
        raise HTTPException(status_code=400, detail="Invalid request_id format")

    state = get_app_state()
    owner_ns, _ = resolve_caller_owner(request)
    existing_owner = state.sse_owners.get(request_id)
    if existing_owner is not None and existing_owner != owner_ns:
        raise HTTPException(status_code=404, detail="Stream not found")

    state.sse_owners[request_id] = owner_ns
    queue = state.get_sse_queue(request_id)

    async def _event_gen() -> AsyncIterator[dict[str, str]]:
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield {
                        "event": event.event_type,
                        "data": event.model_dump_json(),
                    }
                    if event.event_type == "done":
                        break
                except TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    break
        finally:
            state.sse_queues.pop(request_id, None)
            state.sse_owners.pop(request_id, None)

    return EventSourceResponse(_event_gen())
