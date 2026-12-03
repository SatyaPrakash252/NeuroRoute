"""NeuroRoute — Tests for circuit breaker."""

from __future__ import annotations

import time

from backend.core.types import ProviderName
from backend.providers.circuit_breaker import CircuitBreaker, CircuitState


class TestCircuitBreaker:
    """Test the circuit breaker pattern implementation."""

    def test_starts_closed(self) -> None:
        cb = CircuitBreaker(ProviderName.GOOGLE_AI, failure_threshold=3)
        assert cb.state == CircuitState.CLOSED
        assert cb.is_available

    def test_opens_after_threshold_failures(self) -> None:
        cb = CircuitBreaker(ProviderName.GOOGLE_AI, failure_threshold=3)
        cb.record_failure("error 1")
        cb.record_failure("error 2")
        assert cb.state == CircuitState.CLOSED  # Not yet
        cb.record_failure("error 3")
        assert cb.state == CircuitState.OPEN
        assert not cb.is_available

    def test_success_resets_failure_count(self) -> None:
        cb = CircuitBreaker(ProviderName.GROQ, failure_threshold=3)
        cb.record_failure("err")
        cb.record_failure("err")
        cb.record_success()
        cb.record_failure("err")
        cb.record_failure("err")
        # Only 2 consecutive failures, not 3
        assert cb.state == CircuitState.CLOSED

    def test_transitions_to_half_open_after_reset_timeout(self) -> None:
        cb = CircuitBreaker(ProviderName.OPENROUTER, failure_threshold=1, reset_timeout=0.1)
        cb.record_failure("err")
        assert cb.state == CircuitState.OPEN

        # Wait for reset timeout
        time.sleep(0.15)
        assert cb.state == CircuitState.HALF_OPEN
        assert cb.is_available  # One probe request allowed

    def test_half_open_success_closes_circuit(self) -> None:
        cb = CircuitBreaker(ProviderName.GOOGLE_AI, failure_threshold=1, reset_timeout=0.05)
        cb.record_failure("err")
        time.sleep(0.1)
        assert cb.state == CircuitState.HALF_OPEN

        cb.record_success()
        assert cb.state == CircuitState.CLOSED

    def test_half_open_failure_reopens_circuit(self) -> None:
        cb = CircuitBreaker(ProviderName.GOOGLE_AI, failure_threshold=1, reset_timeout=0.05)
        cb.record_failure("err")
        time.sleep(0.1)
        assert cb.state == CircuitState.HALF_OPEN

        cb.record_failure("err again")
        assert cb.state == CircuitState.OPEN

    def test_manual_reset(self) -> None:
        cb = CircuitBreaker(ProviderName.GROQ, failure_threshold=1)
        cb.record_failure("err")
        assert cb.state == CircuitState.OPEN

        cb.reset()
        assert cb.state == CircuitState.CLOSED
        assert cb.is_available

    def test_to_dict(self) -> None:
        cb = CircuitBreaker(ProviderName.GOOGLE_AI, failure_threshold=2)
        cb.record_failure("test error")
        d = cb.to_dict()
        assert d["provider"] == "google_ai"
        assert d["state"] == "closed"
        assert d["failure_count"] == 1
        assert d["last_error"] == "test error"
