"""NeuroRoute — OpenRouter provider adapter.

OpenRouter provides an OpenAI-compatible API with access to many free models.
Key features:
- Use `model:free` suffix for free models
- Use `openrouter/free` for automatic free-model routing
- Response includes provider info and pricing in headers
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from backend.core.types import ProviderName
from backend.providers.base import (
    CompletionRequest,
    CompletionResponse,
    ProviderAdapter,
    StreamChunk,
    sanitize_error_message,
)

logger = logging.getLogger(__name__)


class OpenRouterAdapter(ProviderAdapter):
    """Adapter for OpenRouter API (OpenAI-compatible)."""

    name = ProviderName.OPENROUTER

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        super().__init__(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
            timeout=timeout,
        )

    def format_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """OpenRouter uses OpenAI format — pass through with minor cleanup."""
        formatted: list[dict[str, Any]] = []
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, list):
                # Keep multimodal format — OpenRouter supports it for vision models
                formatted.append(
                    {
                        "role": msg.get("role", "user"),
                        "content": content,
                    }
                )
            else:
                formatted.append(
                    {
                        "role": msg.get("role", "user"),
                        "content": content,
                    }
                )
        return formatted

    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Send a completion request to OpenRouter."""
        start_time = time.monotonic()
        client = await self.get_client()

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/neuroroute",  # Required by OpenRouter
            "X-Title": "NeuroRoute",
        }

        body: dict[str, Any] = {
            "model": request.model,
            "messages": self.format_messages(request.messages),
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "stream": False,
        }

        try:
            resp = await client.post(url, json=body, headers=headers)
            latency_ms = (time.monotonic() - start_time) * 1000

            if resp.status_code != 200:
                _retryable, reason = self.classify_error(resp.status_code, resp.text)
                return CompletionResponse(
                    provider=self.name,
                    model=request.model,
                    latency_ms=latency_ms,
                    error=f"[{resp.status_code}] {reason}",
                )

            data = resp.json()
            return self._parse_response(data, request.model, latency_ms)

        except httpx.TimeoutException:
            latency_ms = (time.monotonic() - start_time) * 1000
            return CompletionResponse(
                provider=self.name,
                model=request.model,
                latency_ms=latency_ms,
                error="Timeout",
            )
        except Exception as e:
            latency_ms = (time.monotonic() - start_time) * 1000
            return CompletionResponse(
                provider=self.name,
                model=request.model,
                latency_ms=latency_ms,
                error=sanitize_error_message(str(e)) or "Provider request failed",
            )

    async def stream(self, request: CompletionRequest) -> AsyncIterator[StreamChunk]:
        """Stream a completion response from OpenRouter."""
        client = await self.get_client()

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/neuroroute",
            "X-Title": "NeuroRoute",
        }

        body: dict[str, Any] = {
            "model": request.model,
            "messages": self.format_messages(request.messages),
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "stream": True,
        }

        try:
            async with client.stream("POST", url, json=body, headers=headers) as resp:
                if resp.status_code != 200:
                    yield StreamChunk(error=f"HTTP {resp.status_code}")
                    return

                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:]
                    if data_str.strip() == "[DONE]":
                        yield StreamChunk(done=True)
                        return
                    try:
                        data = json.loads(data_str)
                        choices = data.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield StreamChunk(content=content)
                    except json.JSONDecodeError:
                        continue

            yield StreamChunk(done=True)

        except Exception as e:
            yield StreamChunk(error=sanitize_error_message(str(e)), done=True)

    def _parse_response(
        self, data: dict[str, Any], model: str, latency_ms: float
    ) -> CompletionResponse:
        """Parse OpenRouter API response (OpenAI format with extensions)."""
        # Check for OpenRouter-specific errors
        if "error" in data:
            err = data["error"]
            err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            return CompletionResponse(
                provider=self.name,
                model=model,
                latency_ms=latency_ms,
                error=err_msg,
            )

        choices = data.get("choices", [])
        if not choices:
            return CompletionResponse(
                provider=self.name,
                model=model,
                latency_ms=latency_ms,
                error="No choices in response",
            )

        choice = choices[0]
        message = choice.get("message", {})
        content = message.get("content", "")

        usage = data.get("usage", {})
        tokens_in = usage.get("prompt_tokens", 0)
        tokens_out = usage.get("completion_tokens", 0)

        finish_reason = choice.get("finish_reason", "stop")

        # OpenRouter may return the actual model used (different from requested)
        actual_model = data.get("model", model)

        return CompletionResponse(
            content=content,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=actual_model,
            provider=self.name,
            latency_ms=latency_ms,
            finish_reason=finish_reason,
            raw_response=data,
        )
