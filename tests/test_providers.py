"""NeuroRoute — Tests for key pool and rate limiting."""

from __future__ import annotations

import pytest

from backend.core.types import ProviderName, Tier
from backend.providers.key_pool import KeyPool, TokenBucket


class TestTokenBucket:
    """Test the token bucket rate limiter."""

    def test_initial_capacity(self) -> None:
        bucket = TokenBucket(capacity=10.0, refill_rate=1.0)
        assert bucket.available >= 9.9  # Allow float imprecision

    def test_consume_reduces_tokens(self) -> None:
        bucket = TokenBucket(capacity=10.0, refill_rate=0.0)  # No refill
        assert bucket.try_consume(3.0)
        assert bucket.available == pytest.approx(7.0, abs=0.1)

    def test_consume_fails_when_empty(self) -> None:
        bucket = TokenBucket(capacity=2.0, refill_rate=0.0)
        assert bucket.try_consume(1.0)
        assert bucket.try_consume(1.0)
        assert not bucket.try_consume(1.0)

    def test_refills_over_time(self) -> None:
        bucket = TokenBucket(capacity=10.0, refill_rate=100.0)  # Fast refill for testing
        bucket.try_consume(10.0)
        # Sleep briefly for refill
        import time

        time.sleep(0.05)
        assert bucket.available > 0

    def test_does_not_exceed_capacity(self) -> None:
        bucket = TokenBucket(capacity=5.0, refill_rate=1000.0)  # Very fast refill
        import time

        time.sleep(0.01)
        assert bucket.available <= 5.0


class TestKeyPool:
    """Test the key pool provider selection and failover."""

    def test_register_and_get_status(self) -> None:
        pool = KeyPool()
        # We can't easily test with real adapters, but we can test the structure
        statuses = pool.get_provider_statuses()
        assert isinstance(statuses, list)

    def test_no_providers_returns_none(self) -> None:
        pool = KeyPool()
        result = pool.get_available_provider(
            tier=Tier.T1,
            tier_providers=[ProviderName.GOOGLE_AI],
        )
        assert result is None  # No adapters registered
