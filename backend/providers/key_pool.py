"""NeuroRoute — Key pool with token-bucket rate limiting and failover.

Manages multiple provider adapters, tracks per-provider usage, and selects
the best available provider for each request based on:
1. Circuit breaker state (is the provider healthy?)
2. Rate limit headroom (RPM/RPD/TPM/TPD budgets)
3. Priority order from tiers.yaml

This is the resilience core — if provider A is exhausted, we fall back to B,
then C, then cached/replay mode.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from backend.core.types import ProviderName, ProviderStatus, Tier
from backend.providers.base import (
    CompletionRequest,
    CompletionResponse,
    ProviderAdapter,
    sanitize_error_message,
)
from backend.providers.circuit_breaker import CircuitBreaker

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Token bucket rate limiter
# ---------------------------------------------------------------------------


@dataclass
class TokenBucket:
    """Simple token-bucket rate limiter.

    Tokens refill at a constant rate. Each request consumes tokens.
    When empty, requests are denied until tokens refill.
    """

    capacity: float
    refill_rate: float  # tokens per second
    tokens: float = field(init=False)
    last_refill: float = field(init=False)

    def __post_init__(self) -> None:
        self.tokens = self.capacity
        self.last_refill = time.monotonic()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

    def try_consume(self, amount: float = 1.0) -> bool:
        """Try to consume tokens. Returns True if allowed, False if rate-limited."""
        self._refill()
        if self.tokens >= amount:
            self.tokens -= amount
            return True
        return False

    @property
    def available(self) -> float:
        self._refill()
        return self.tokens


@dataclass
class ProviderRateLimiter:
    """Per-provider rate limiter with RPM + RPD + TPM + TPD buckets."""

    provider: ProviderName
    rpm_bucket: TokenBucket
    rpd_bucket: TokenBucket
    tpm_bucket: TokenBucket
    tpd_bucket: TokenBucket | None = None

    def can_request(self) -> bool:
        """Check if a request is allowed (doesn't consume tokens)."""
        return self.rpm_bucket.available >= 1.0 and self.rpd_bucket.available >= 1.0

    def consume_request(self, tokens: int = 0) -> bool:
        """Try to consume a request + token budget. Returns True if allowed."""
        if not self.rpm_bucket.try_consume(1.0):
            return False
        if not self.rpd_bucket.try_consume(1.0):
            return False
        if tokens > 0:
            self.tpm_bucket.try_consume(float(tokens))
            if self.tpd_bucket:
                self.tpd_bucket.try_consume(float(tokens))
        return True

    def record_tokens_used(self, tokens: int) -> None:
        """Record actual token usage after a request completes."""
        self.tpm_bucket.try_consume(float(tokens))
        if self.tpd_bucket:
            self.tpd_bucket.try_consume(float(tokens))


# ---------------------------------------------------------------------------
# Key pool
# ---------------------------------------------------------------------------


def _build_rate_limiter(provider: ProviderName, limits: dict[str, Any]) -> ProviderRateLimiter:
    """Build rate limiter from provider limits config."""
    rpm = limits.get("rpm", 30)
    rpd = limits.get("rpd", 1000)
    tpm = limits.get("tpm", 100000)
    tpd = limits.get("tpd", 0)

    return ProviderRateLimiter(
        provider=provider,
        rpm_bucket=TokenBucket(capacity=float(rpm), refill_rate=rpm / 60.0),
        rpd_bucket=TokenBucket(capacity=float(rpd), refill_rate=rpd / 86400.0),
        tpm_bucket=TokenBucket(capacity=float(tpm), refill_rate=tpm / 60.0),
        tpd_bucket=(
            TokenBucket(capacity=float(tpd), refill_rate=tpd / 86400.0) if tpd > 0 else None
        ),
    )


class KeyPool:
    """Manages provider adapters, rate limiting, and failover.

    For each tier, maintains an ordered list of providers. When a request
    comes in, selects the first provider that is:
    1. Healthy (circuit breaker not open)
    2. Under rate limits
    3. Has a valid API key

    If all providers for a tier are exhausted, returns None to trigger
    cached/replay fallback.
    """

    def __init__(self) -> None:
        self._adapters: dict[ProviderName, ProviderAdapter] = {}
        self._circuit_breakers: dict[ProviderName, CircuitBreaker] = {}
        self._rate_limiters: dict[ProviderName, ProviderRateLimiter] = {}
        self._usage_counters: dict[ProviderName, dict[str, int]] = {}

    def register_provider(
        self,
        provider: ProviderName,
        adapter: ProviderAdapter,
        limits: dict[str, Any],
        circuit_breaker_threshold: int = 5,
        circuit_breaker_reset: float = 60.0,
    ) -> None:
        """Register a provider adapter with its rate limits and circuit breaker."""
        self._adapters[provider] = adapter
        self._circuit_breakers[provider] = CircuitBreaker(
            provider=provider,
            failure_threshold=circuit_breaker_threshold,
            reset_timeout=circuit_breaker_reset,
        )
        self._rate_limiters[provider] = _build_rate_limiter(provider, limits)
        self._usage_counters[provider] = {"requests": 0, "tokens": 0}

    def get_available_provider(
        self,
        tier: Tier,
        tier_providers: list[ProviderName],
        exclude_families: set[str] | None = None,
    ) -> tuple[ProviderAdapter, ProviderName] | None:
        """Select the best available provider for a tier.

        Args:
            tier: Which tier we need.
            tier_providers: Ordered list of providers for this tier (from tiers.yaml).
            exclude_families: Model families to exclude (for cross-family verification).

        Returns:
            (adapter, provider_name) or None if all exhausted.
        """
        for provider in tier_providers:
            # Check if registered
            if provider not in self._adapters:
                continue

            # Check circuit breaker
            cb = self._circuit_breakers[provider]
            if not cb.is_available:
                logger.debug("Provider %s skipped: circuit %s", provider.value, cb.state.value)
                continue

            # Check rate limits
            rl = self._rate_limiters[provider]
            if not rl.can_request():
                logger.debug("Provider %s skipped: rate limited", provider.value)
                continue

            # Check family exclusion (for verification)
            if exclude_families:
                # Simple heuristic: provider name implies family
                # Google AI → Gemini family, Groq → varies, OpenRouter → varies
                # More sophisticated family tracking would go here
                pass

            return self._adapters[provider], provider

        logger.warning("No available provider for tier %s", tier.value)
        return None

    async def execute(
        self,
        request: CompletionRequest,
        tier_providers: list[ProviderName],
    ) -> CompletionResponse:
        """Execute a completion request with automatic failover.

        Tries each provider in order until one succeeds or all are exhausted.
        """
        last_error = "No providers available"
        saw_rate_limit = False

        for provider_name in tier_providers:
            if provider_name not in self._adapters:
                continue

            cb = self._circuit_breakers[provider_name]
            if not cb.is_available:
                continue

            rl = self._rate_limiters[provider_name]
            if not rl.consume_request():
                saw_rate_limit = True
                continue

            adapter = self._adapters[provider_name]
            try:
                response = await adapter.complete(request)
                if response.ok:
                    cb.record_success()
                    self._usage_counters[provider_name]["requests"] += 1
                    self._usage_counters[provider_name]["tokens"] += (
                        response.tokens_in + response.tokens_out
                    )
                    rl.record_tokens_used(response.tokens_in + response.tokens_out)
                    response.provider = provider_name
                    return response
                else:
                    err_msg = response.error or "Unknown error"
                    if "429" in err_msg or "rate limit" in err_msg.lower():
                        # Drain bucket briefly so failover occurs immediately without tripping outage breaker
                        rl.rpm_bucket.tokens = 0.0
                        saw_rate_limit = True
                    else:
                        cb.record_failure(err_msg)
                    last_error = err_msg
            except Exception as e:
                safe_err = sanitize_error_message(str(e))
                cb.record_failure(safe_err)
                last_error = safe_err
                logger.warning("Provider %s failed: %s", provider_name.value, safe_err)

        if saw_rate_limit and "rate limit" not in last_error.lower():
            last_error = f"[429] Rate limited ({last_error})"
        return CompletionResponse(error=f"All providers exhausted: {last_error}")

    def get_provider_statuses(self) -> list[ProviderStatus]:
        """Get health status of all registered providers."""
        statuses: list[ProviderStatus] = []
        for provider_name in self._adapters:
            cb = self._circuit_breakers.get(provider_name)
            counters = self._usage_counters.get(provider_name, {})
            statuses.append(
                ProviderStatus(
                    name=provider_name,
                    healthy=cb.is_available if cb else True,
                    circuit_open=not cb.is_available if cb else False,
                    requests_today=counters.get("requests", 0),
                    tokens_today=counters.get("tokens", 0),
                    last_error=cb.last_error if cb else None,
                )
            )
        return statuses

    async def close_all(self) -> None:
        """Close all provider HTTP clients."""
        for adapter in self._adapters.values():
            await adapter.close()
