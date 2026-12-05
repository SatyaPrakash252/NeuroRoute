"""NeuroRoute — Google AI Studio (Gemini) provider adapter.

Uses the Gemini REST API via httpx. Supports:
- Chat completions (generateContent)
- Streaming (streamGenerateContent)
- Token counting from response metadata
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


class GoogleAIAdapter(ProviderAdapter):
    """Adapter for Google AI Studio (Gemini) REST API."""

    name = ProviderName.GOOGLE_AI

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        super().__init__(
            api_key=api_key,
            base_url="https://generativelanguage.googleapis.com/v1beta",
            timeout=timeout,
        )

    def format_messages(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """Convert OpenAI-style messages to Gemini format.

        Gemini uses {contents: [{role, parts: [{text}]}]} format.
        System messages go into system_instruction.
        """
        contents: list[dict[str, Any]] = []
        system_instruction: str | None = None

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                system_instruction = content if isinstance(content, str) else str(content)
                continue

            # Map roles: OpenAI "assistant" → Gemini "model"
            gemini_role = "model" if role == "assistant" else "user"

            if isinstance(content, str):
                parts = [{"text": content}]
            elif isinstance(content, list):
                # Multimodal content parts
                parts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        parts.append({"text": part["text"]})
                    elif isinstance(part, dict) and part.get("type") == "image_url":
                        # Would handle image data here
                        parts.append({"text": "[Image content]"})
                    else:
                        parts.append({"text": str(part)})
            else:
                parts = [{"text": str(content)}]

            contents.append({"role": gemini_role, "parts": parts})

        result: dict[str, Any] = {"contents": contents}
        if system_instruction:
            result["system_instruction"] = {"parts": [{"text": system_instruction}]}
        return result

    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Send a completion request to Gemini."""
        start_time = time.monotonic()
        client = await self.get_client()

        url = f"{self.base_url}/models/{request.model}:generateContent"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }

        body = self.format_messages(request.messages)
        body["generationConfig"] = {
            "maxOutputTokens": request.max_tokens,
            "temperature": request.temperature,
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
                    error=f"[{resp.status_code}] {sanitize_error_message(reason)}",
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
        """Stream a completion response from Gemini."""
        client = await self.get_client()

        url = f"{self.base_url}/models/{request.model}:streamGenerateContent?alt=sse"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }

        body = self.format_messages(request.messages)
        body["generationConfig"] = {
            "maxOutputTokens": request.max_tokens,
            "temperature": request.temperature,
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
                        candidates = data.get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            text = "".join(p.get("text", "") for p in parts)
                            yield StreamChunk(content=text)
                    except json.JSONDecodeError:
                        continue

            yield StreamChunk(done=True)

        except Exception as e:
            yield StreamChunk(error=sanitize_error_message(str(e)), done=True)

    def _parse_response(
        self, data: dict[str, Any], model: str, latency_ms: float
    ) -> CompletionResponse:
        """Parse Gemini API response into our standard format."""
        candidates = data.get("candidates", [])
        if not candidates:
            # Check for safety blocks or empty responses
            block_reason = data.get("promptFeedback", {}).get("blockReason", "")
            return CompletionResponse(
                provider=self.name,
                model=model,
                latency_ms=latency_ms,
                error=f"No candidates returned. Block reason: {block_reason}"
                if block_reason
                else "No candidates returned",
            )

        candidate = candidates[0]
        content_parts = candidate.get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in content_parts)

        # Token usage from metadata
        usage = data.get("usageMetadata", {})
        tokens_in = usage.get("promptTokenCount", 0)
        tokens_out = usage.get("candidatesTokenCount", 0)

        # Finish reason
        finish_reason = candidate.get("finishReason", "STOP")

        # Average logprob if available
        logprob_mean: float | None = None
        logprobs_result = candidate.get("logprobsResult")
        if logprobs_result:
            chosen = logprobs_result.get("chosenCandidates", [])
            if chosen:
                probs = [c.get("logProbability", 0) for c in chosen if "logProbability" in c]
                if probs:
                    logprob_mean = sum(probs) / len(probs)

        return CompletionResponse(
            content=text,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=model,
            provider=self.name,
            latency_ms=latency_ms,
            logprob_mean=logprob_mean,
            finish_reason=finish_reason.lower(),
            raw_response=data,
        )
