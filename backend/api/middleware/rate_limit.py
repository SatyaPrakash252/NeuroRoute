"""NeuroRoute — In-memory sliding-window rate limiter & input-size guard middleware."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MB (accommodates image/audio uploads)
MAX_JSON_BODY_BYTES = 256 * 1024  # 256 KB for text JSON routes


class RateLimitAndSizeMiddleware(BaseHTTPMiddleware):
    """Enforces per-client RPM limits and request body size bounds."""

    def __init__(self, app: Any, rpm: int = 60) -> None:
        super().__init__(app)
        self.rpm = rpm
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next: Callable[..., Any]) -> Response:
        # 1. Input size guard via Content-Length header
        cl_header = request.headers.get("content-length")
        if cl_header:
            try:
                content_len = int(cl_header)
                limit = (
                    MAX_BODY_BYTES
                    if request.url.path.startswith("/api/upload")
                    else MAX_JSON_BODY_BYTES
                )
                if content_len > limit:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request payload exceeds limit ({limit} bytes)"},
                    )
            except ValueError:
                pass

        # 2. Skip rate limit on healthcheck
        if request.url.path == "/health":
            return await call_next(request)  # type: ignore[no-any-return]

        # 3. Sliding window rate limit per client IP
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        window = self._hits[client_ip]
        while window and now - window[0] > 60.0:
            window.popleft()

        if len(window) >= self.rpm:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please wait before retrying."},
                headers={"Retry-After": "60"},
            )
        window.append(now)
        return await call_next(request)  # type: ignore[no-any-return]
