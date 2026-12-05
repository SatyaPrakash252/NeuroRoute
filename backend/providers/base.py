"""NeuroRoute — Provider adapter interface.

Every inference provider (Google AI Studio, Groq, OpenRouter, etc.) implements
this interface. The key pool + tier config selects which adapter to call.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx

from backend.core.types import NodeResult, NodeStatus, NodeType, ProviderName, Tier


def sanitize_error_message(message: str, max_len: int = 200) -> str:
    """Strip query secrets, Bearer tokens, and excessive length from provider error text."""
    cleaned = re.sub(r"([?&](?:key|api_key|token)=)[^&\s]+", r"\1[REDACTED]", message, flags=re.I)
    cleaned = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1[REDACTED]", cleaned, flags=re.I)
    cleaned = re.sub(
        r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|gsk_[A-Za-z0-9]{16,})\b",
        "[REDACTED_KEY]",
        cleaned,
    )
    return cleaned.strip()[:max_len]


# ---------------------------------------------------------------------------
# Completion types
# ---------------------------------------------------------------------------


@dataclass
class CompletionRequest:
    """Standardised request to any provider."""

    messages: list[dict[str, Any]]
    model: str
    tier: Tier
    max_tokens: int = 2048
    temperature: float = 0.3
    stream: bool = False
    timeout_seconds: float = 30.0
    request_id: str = ""


@dataclass
class CompletionResponse:
    """Standardised response from any provider."""

    content: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    provider: ProviderName = ProviderName.LOCAL
    latency_ms: float = 0.0
    logprob_mean: float | None = None
    finish_reason: str = "stop"
    raw_response: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_node_result(self, node_id: str, node_type: NodeType, shadow_cost: float) -> NodeResult:
        """Convert to a NodeResult for the receipt."""
        return NodeResult(
            id=node_id,
            type=node_type,
            status=NodeStatus.SUCCESS if self.ok else NodeStatus.ERROR,
            latency_ms=self.latency_ms,
            tokens_in=self.tokens_in,
            tokens_out=self.tokens_out,
            shadow_cost=shadow_cost,
            output=self.content if self.ok else None,
            provider=self.provider,
            model_id=self.model,
            error=self.error,
        )


@dataclass
class StreamChunk:
    """A single chunk from a streaming response."""

    content: str = ""
    done: bool = False
    tokens_so_far: int = 0
    error: str | None = None


# ---------------------------------------------------------------------------
# Provider adapter interface
# ---------------------------------------------------------------------------


class ProviderAdapter(ABC):
    """Base class for all inference provider adapters.

    Each adapter handles:
    - Authentication (API key management)
    - Request formatting (provider-specific API format)
    - Response parsing (back to our standard types)
    - Error classification (retryable vs fatal)
    - Streaming support
    """

    name: ProviderName

    def __init__(self, api_key: str, base_url: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def get_client(self) -> httpx.AsyncClient:
        """Get or create the shared HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout, connect=10.0),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    @abstractmethod
    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Send a completion request and return the full response."""
        ...

    @abstractmethod
    def stream(self, request: CompletionRequest) -> AsyncIterator[StreamChunk]:
        """Send a completion request and yield streaming chunks."""
        ...

    @abstractmethod
    def format_messages(self, messages: list[dict[str, Any]]) -> Any:
        """Format messages into provider-specific format."""
        ...

    def classify_error(self, status_code: int, body: str) -> tuple[bool, str]:
        """Classify an HTTP error as (retryable, reason).

        Returns (True, reason) for retryable errors (429, 5xx),
        (False, reason) for fatal errors (401, 403, 400).
        """
        if status_code == 429:
            return True, "Rate limited"
        if status_code >= 500:
            return True, f"Server error {status_code}"
        if status_code == 401:
            return False, "Invalid API key"
        if status_code == 403:
            return False, "Forbidden"
        return False, f"Client error {status_code}: {body[:200]}"

    def compute_shadow_cost(self, tokens_in: int, tokens_out: int, tier_config: Any) -> float:
        """Compute shadow cost in USD based on tier pricing."""
        input_cost = (tokens_in / 1_000_000) * getattr(tier_config, "shadow_input_per_1m", 0)
        output_cost = (tokens_out / 1_000_000) * getattr(tier_config, "shadow_output_per_1m", 0)
        return round(input_cost + output_cost, 8)
