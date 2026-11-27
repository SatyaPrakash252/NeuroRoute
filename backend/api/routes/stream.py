"""NeuroRoute — SSE live node-event stream endpoint."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from backend.api.deps import get_app_state

router = APIRouter()


@router.get("/api/stream/{request_id}")
async def stream_events(request_id: str) -> EventSourceResponse:
    state = get_app_state()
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

    return EventSourceResponse(_event_gen())
