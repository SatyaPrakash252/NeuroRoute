"""NeuroRoute — Application configuration.

Loads settings from environment variables (.env file) and config files
(tiers.yaml, pricing.yaml). Single source for all runtime config.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import field_validator
from pydantic_settings import BaseSettings

from backend.core.types import ProviderName, Tier, TierConfig

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
BENCH_DIR = PROJECT_ROOT / "bench"
RESULTS_DIR = BENCH_DIR / "results"
DATASETS_DIR = BENCH_DIR / "datasets"
DOCS_DIR = PROJECT_ROOT / "docs"


# ---------------------------------------------------------------------------
# Settings (from .env)
# ---------------------------------------------------------------------------


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # --- Provider keys ---
    google_ai_studio_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""

    # --- App ---
    neuroroute_env: str = "development"
    neuroroute_log_level: str = "INFO"
    neuroroute_host: str = "0.0.0.0"
    neuroroute_port: int = 8000
    neuroroute_api_key: str = ""  # Optional gateway auth

    @field_validator("neuroroute_api_key", mode="before")
    @classmethod
    def _strip_empty_env_comment(cls, v: Any) -> str:
        """Ignore unstripped inline comments (e.g. `NEUROROUTE_API_KEY= # Optional...`) in .env."""
        s = str(v or "").strip()
        return "" if s.startswith("#") else s

    # --- Security ---
    neuroroute_cors_origins: str = "http://localhost:5173,http://localhost:3000"
    neuroroute_rate_limit_rpm: int = 60
    neuroroute_daily_request_cap: int = 500
    neuroroute_per_ip_daily_cap: int = 150
    neuroroute_trusted_proxy_count: int = 0

    # --- Provider tuning ---
    provider_timeout_seconds: int = 30
    provider_max_retries: int = 3
    provider_circuit_breaker_threshold: int = 5
    provider_circuit_breaker_reset_seconds: int = 60

    # --- Cache ---
    semantic_cache_enabled: bool = True
    semantic_cache_similarity_threshold: float = 0.95
    semantic_cache_max_entries: int = 1000
    semantic_cache_ttl_seconds: int = 3600

    # --- Database ---
    database_url: str = f"sqlite+aiosqlite:///{PROJECT_ROOT / 'neuroroute.db'}"

    # --- Benchmark ---
    bench_max_concurrent_requests: int = 5
    bench_provider_spread: bool = True

    model_config = {"env_file": str(PROJECT_ROOT / ".env"), "env_file_encoding": "utf-8"}

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            o.strip()
            for o in self.neuroroute_cors_origins.split(",")
            if o.strip() and o.strip() != "*"
        ]

    @property
    def is_production(self) -> bool:
        return self.neuroroute_env == "production"

    def has_provider_key(self, provider: ProviderName) -> bool:
        """Check if we have an API key for a provider."""
        key_map: dict[ProviderName, str] = {
            ProviderName.GOOGLE_AI: self.google_ai_studio_api_key,
            ProviderName.GROQ: self.groq_api_key,
            ProviderName.OPENROUTER: self.openrouter_api_key,
            ProviderName.LOCAL: "always",
        }
        return bool(key_map.get(provider, ""))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()


# ---------------------------------------------------------------------------
# Tier configuration (from tiers.yaml)
# ---------------------------------------------------------------------------


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML file, returning empty dict if missing."""
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@lru_cache(maxsize=1)
def load_tier_configs() -> dict[Tier, TierConfig]:
    """Load tier definitions from tiers.yaml."""
    data = _load_yaml(BACKEND_DIR / "tiers.yaml")
    configs: dict[Tier, TierConfig] = {}
    for tier_key, tier_data in data.get("tiers", {}).items():
        tier = Tier(tier_key)
        configs[tier] = TierConfig(
            tier=tier,
            providers=[ProviderName(p) for p in tier_data.get("providers", [])],
            models=tier_data.get("models", {}),
            max_tokens=tier_data.get("max_tokens", 2048),
            temperature=tier_data.get("temperature", 0.3),
            shadow_input_per_1m=tier_data.get("shadow_input_per_1m", 0.0),
            shadow_output_per_1m=tier_data.get("shadow_output_per_1m", 0.0),
        )
    return configs


@lru_cache(maxsize=1)
def load_pricing() -> dict[str, Any]:
    """Load shadow pricing from pricing.yaml."""
    return _load_yaml(BACKEND_DIR / "pricing.yaml")


def get_git_commit() -> str | None:
    """Get the current short git commit hash, or None."""
    try:
        import subprocess

        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            cwd=str(PROJECT_ROOT),
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None
