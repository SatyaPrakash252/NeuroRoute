"""NeuroRoute — Circuit breaker for provider resilience.

Implements the circuit breaker pattern:
- CLOSED: requests flow normally, failures counted
- OPEN: requests immediately fail (provider is down), no external calls
- HALF_OPEN: one probe request allowed; if it succeeds, close the circuit

This prevents hammering a failing provider and allows graceful failover.
"""

from __future__ import annotations

import time
from enum import StrEnum
from typing import Any

from backend.core.types import ProviderName


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Per-provider circuit breaker.

    Args:
        provider: Which provider this circuit protects.
        failure_threshold: Number of consecutive failures before opening.
        reset_timeout: Seconds to wait in OPEN state before trying HALF_OPEN.
        success_threshold: Successes in HALF_OPEN before closing.
    """

    def __init__(
        self,
        provider: ProviderName,
        failure_threshold: int = 5,
        reset_timeout: float = 60.0,
        success_threshold: int = 1,
    ) -> None:
        self.provider = provider
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.success_threshold = success_threshold

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: float | None = None
        self._last_error: str | None = None

    @property
    def state(self) -> CircuitState:
        """Current state, with automatic transition from OPEN → HALF_OPEN."""
        if (
            self._state == CircuitState.OPEN
            and self._last_failure_time is not None
            and time.monotonic() - self._last_failure_time >= self.reset_timeout
        ):
            self._state = CircuitState.HALF_OPEN
            self._success_count = 0
        return self._state

    @property
    def is_available(self) -> bool:
        """Whether requests are currently allowed through."""
        return self.state != CircuitState.OPEN

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def record_success(self) -> None:
        """Record a successful request."""
        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self.success_threshold:
                self._state = CircuitState.CLOSED
                self._failure_count = 0
                self._success_count = 0
        else:
            # In CLOSED state, reset failure count on success
            self._failure_count = 0

    def record_failure(self, error: str = "") -> None:
        """Record a failed request."""
        self._failure_count += 1
        self._last_failure_time = time.monotonic()
        self._last_error = error

        if self._state == CircuitState.HALF_OPEN:
            # Probe failed — reopen the circuit
            self._state = CircuitState.OPEN
        elif self._failure_count >= self.failure_threshold:
            self._state = CircuitState.OPEN

    def reset(self) -> None:
        """Manually reset the circuit to CLOSED."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time = None
        self._last_error = None

    def to_dict(self) -> dict[str, Any]:
        """Serialise state for API/debugging."""
        return {
            "provider": self.provider.value,
            "state": self.state.value,
            "failure_count": self._failure_count,
            "is_available": self.is_available,
            "last_error": self._last_error,
        }
