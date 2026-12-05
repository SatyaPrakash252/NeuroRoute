"""NeuroRoute — Sliding-window rate limiter & streaming input-size guard middleware."""

from __future__ import annotations

import time
from collections import OrderedDict, deque

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MB (accommodates image/audio uploads)
MAX_JSON_BODY_BYTES = 256 * 1024  # 256 KB for text JSON routes
MAX_TRACKED_IPS = 4096
METERED_DAILY_PATHS = {"/api/route", "/v1/chat/completions", "/api/bench/run", "/api/upload"}


class _PayloadTooLargeError(Exception):
    """Raised when streamed request bytes exceed the configured route cap."""


class RateLimitAndSizeMiddleware:
    """Pure ASGI middleware enforcing per-IP RPM limits, daily quota cap, and streaming body bounds."""

    def __init__(
        self,
        app: ASGIApp,
        rpm: int = 60,
        daily_cap: int = 500,
        per_ip_daily_cap: int = 150,
        trusted_proxy_count: int = 0,
        max_tracked_ips: int = MAX_TRACKED_IPS,
    ) -> None:
        self.app = app
        self.rpm = rpm
        self.daily_cap = max(0, daily_cap)
        self.per_ip_daily_cap = max(0, per_ip_daily_cap)
        self.trusted_proxy_count = max(0, trusted_proxy_count)
        self.max_tracked_ips = max(64, max_tracked_ips)
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._ip_daily: OrderedDict[str, tuple[str, int]] = OrderedDict()
        self._daily_date: str = ""
        self._daily_count: int = 0

    def _resolve_client_ip(self, scope: Scope, headers: dict[bytes, bytes]) -> str:
        """Resolve client IP without trusting forged X-Forwarded-For unless proxy hops are configured."""
        client = scope.get("client")
        direct_ip = client[0] if client else "unknown"
        if self.trusted_proxy_count > 0:
            xff = headers.get(b"x-forwarded-for", b"").decode("latin1").strip()
            if xff:
                parts = [p.strip() for p in xff.split(",") if p.strip()]
                if parts:
                    idx = max(0, len(parts) - self.trusted_proxy_count)
                    return parts[idx]
        return str(direct_ip)

    def _check_rate_limit(self, client_ip: str) -> bool:
        """Return True if allowed, False if RPM limit exceeded."""
        now = time.monotonic()
        window = self._hits.get(client_ip)
        if window is None:
            if len(self._hits) >= self.max_tracked_ips:
                # Evict stale entries first, then oldest tracked IP
                stale = [ip for ip, dq in self._hits.items() if not dq or now - dq[-1] > 60.0]
                for ip in stale:
                    del self._hits[ip]
                while len(self._hits) >= self.max_tracked_ips:
                    self._hits.popitem(last=False)
            window = deque()
            self._hits[client_ip] = window
        else:
            self._hits.move_to_end(client_ip)

        while window and now - window[0] > 60.0:
            window.popleft()

        if len(window) >= self.rpm:
            return False
        window.append(now)
        return True

    def _check_daily_cap(self, client_ip: str, path: str) -> bool:
        """Enforce global and per-IP daily request caps on metered execution endpoints."""
        if path not in METERED_DAILY_PATHS:
            return True
        today = time.strftime("%Y-%m-%d", time.gmtime())
        if today != self._daily_date:
            self._daily_date = today
            self._daily_count = 0
            self._ip_daily.clear()
        if self.daily_cap > 0 and self._daily_count >= self.daily_cap:
            return False
        if self.per_ip_daily_cap > 0:
            ip_date, ip_count = self._ip_daily.get(client_ip, (today, 0))
            if ip_date != today:
                ip_count = 0
            if ip_count >= self.per_ip_daily_cap:
                return False
            if client_ip not in self._ip_daily and len(self._ip_daily) >= self.max_tracked_ips:
                self._ip_daily.popitem(last=False)
            self._ip_daily[client_ip] = (today, ip_count + 1)
            self._ip_daily.move_to_end(client_ip)
        self._daily_count += 1
        return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        limit = MAX_BODY_BYTES if path.startswith("/api/upload") else MAX_JSON_BODY_BYTES

        # 1. Fast reject via Content-Length header when provided
        cl_raw = headers.get(b"content-length")
        if cl_raw is not None:
            try:
                if int(cl_raw.decode("latin1")) > limit:
                    resp = JSONResponse(
                        status_code=413,
                        content={"detail": f"Request payload exceeds limit ({limit} bytes)"},
                    )
                    await resp(scope, receive, send)
                    return
            except ValueError:
                pass

        # 2. Skip rate limit on healthcheck
        if path != "/health":
            client_ip = self._resolve_client_ip(scope, headers)
            if not self._check_rate_limit(client_ip):
                resp = JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please wait before retrying."},
                    headers={"Retry-After": "60"},
                )
                await resp(scope, receive, send)
                return
            if not self._check_daily_cap(client_ip, path):
                resp = JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Public demo daily request cap reached. Please use Replay mode or retry tomorrow."
                    },
                    headers={"Retry-After": "3600", "X-Daily-Requests-Remaining": "0"},
                )
                await resp(scope, receive, send)
                return

        # 3. Enforce body byte cap even when Content-Length is omitted or spoofed
        received_bytes = 0
        too_large = False
        response_started = False

        async def _bounded_receive() -> Message:
            nonlocal received_bytes, too_large
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > limit:
                    too_large = True
                    raise _PayloadTooLargeError()
            return message

        async def _tracking_send(message: Message) -> None:
            nonlocal response_started
            if too_large:
                return
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, _bounded_receive, _tracking_send)
        except _PayloadTooLargeError:
            too_large = True

        if too_large and not response_started:
            resp = JSONResponse(
                status_code=413,
                content={"detail": f"Request payload exceeds limit ({limit} bytes)"},
            )
            await resp(scope, receive, send)
