"""NeuroRoute — Helper to construct a KeyPool from Settings and tiers.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from backend.core.config import BACKEND_DIR, Settings, get_settings
from backend.core.types import ProviderName
from backend.providers.google_ai import GoogleAIAdapter
from backend.providers.groq import GroqAdapter
from backend.providers.key_pool import KeyPool
from backend.providers.openrouter import OpenRouterAdapter


def _load_provider_limits() -> dict[str, dict[str, Any]]:
    path: Path = BACKEND_DIR / "tiers.yaml"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    limits: dict[str, dict[str, Any]] = data.get("provider_limits", {})
    return limits


def build_key_pool(settings: Settings | None = None) -> KeyPool:
    """Create and populate a KeyPool with configured free-tier providers."""
    cfg = settings or get_settings()
    limits = _load_provider_limits()
    pool = KeyPool()
    timeout = float(cfg.provider_timeout_seconds)
    cb_thresh = cfg.provider_circuit_breaker_threshold
    cb_reset = float(cfg.provider_circuit_breaker_reset_seconds)

    if cfg.google_ai_studio_api_key and not cfg.google_ai_studio_api_key.startswith("your_"):
        pool.register_provider(
            ProviderName.GOOGLE_AI,
            GoogleAIAdapter(cfg.google_ai_studio_api_key, timeout=timeout),
            limits.get("google_ai", {}),
            circuit_breaker_threshold=cb_thresh,
            circuit_breaker_reset=cb_reset,
        )

    if cfg.groq_api_key and not cfg.groq_api_key.startswith("your_"):
        pool.register_provider(
            ProviderName.GROQ,
            GroqAdapter(cfg.groq_api_key, timeout=timeout),
            limits.get("groq", {}),
            circuit_breaker_threshold=cb_thresh,
            circuit_breaker_reset=cb_reset,
        )

    if cfg.openrouter_api_key and not cfg.openrouter_api_key.startswith("your_"):
        pool.register_provider(
            ProviderName.OPENROUTER,
            OpenRouterAdapter(cfg.openrouter_api_key, timeout=timeout),
            limits.get("openrouter", {}),
            circuit_breaker_threshold=cb_thresh,
            circuit_breaker_reset=cb_reset,
        )

    return pool
