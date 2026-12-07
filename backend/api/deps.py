"""NeuroRoute — API dependencies & shared application state."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
from typing import Any

import numpy as np
from fastapi import HTTPException, Request

from backend.core.bandit import LinUCBBandit
from backend.core.cache import SemanticCache
from backend.core.confidence import ConfidenceEngine
from backend.core.config import DATASETS_DIR, PROJECT_ROOT, Settings, get_settings
from backend.core.controller import Controller
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.planner import PathwayPlanner
from backend.core.types import PolicyDial, SSENodeEvent
from backend.db.repository import Repository
from backend.nodes.registry import build_node_runners
from backend.nodes.retrieve import LocalRetriever, Passage
from backend.providers.key_pool import KeyPool
from backend.providers.setup import build_key_pool


class AppState:
    """Container for singleton runtime services."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.key_pool: KeyPool = build_key_pool(self.settings)

        artifacts_dir = PROJECT_ROOT / "bench" / "artifacts"
        router_model = artifacts_dir / "router_model.json"
        calibrator_file = artifacts_dir / "calibrator.json"

        self.estimator = ComplexityEstimator(
            model_path=router_model if router_model.exists() else None,
            use_embeddings=True,
        )
        # Share the single MiniLM ONNX session with LocalRetriever to avoid ~100MB duplicate RSS
        self.retriever = LocalRetriever(embedder_getter=self.estimator._get_embedder)
        self.cache = SemanticCache(
            similarity_threshold=self.settings.semantic_cache_similarity_threshold,
            max_entries=self.settings.semantic_cache_max_entries,
            ttl_seconds=float(self.settings.semantic_cache_ttl_seconds),
            enabled=self.settings.semantic_cache_enabled,
        )
        self.planner = PathwayPlanner()
        self.confidence_engine = ConfidenceEngine(
            calibrator_path=calibrator_file if calibrator_file.exists() else None
        )
        self.controller = Controller(self.planner)
        self.bandit = LinUCBBandit()
        self.policy = PolicyDial(quality_bias=0.5)
        self.repo = Repository(self.settings.database_url)

        self.executor = DAGExecutor(
            node_runners=build_node_runners(self.key_pool, retriever=self.retriever),
            default_timeout=float(self.settings.provider_timeout_seconds),
            max_retries=self.settings.provider_max_retries,
        )
        self.orchestrator = NeuroRouteOrchestrator(
            executor=self.executor,
            estimator=self.estimator,
            planner=self.planner,
            confidence_engine=self.confidence_engine,
            controller=self.controller,
            cache=self.cache,
            bandit=self.bandit,
            use_bandit=True,
        )
        self.sse_queues: dict[str, asyncio.Queue[SSENodeEvent]] = {}
        self.sse_owners: dict[str, str] = {}
        self._session_secret: bytes = (
            hashlib.sha256(self.settings.neuroroute_api_key.encode("utf-8")).digest()
            if self.settings.neuroroute_api_key.strip()
            else secrets.token_bytes(32)
        )
        self._warmup_task: asyncio.Task[Any] | None = None

    def _warmup_sync(self) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return
        self.estimator._get_embedder()
        corpus_path = DATASETS_DIR / "rag_corpus.json"
        vec_cache_path = PROJECT_ROOT / "bench" / "artifacts" / "rag_vectors.npy"
        if corpus_path.exists() and not self.retriever._passages:
            try:
                with open(corpus_path, encoding="utf-8") as f:
                    items = json.load(f)
                passages = [
                    Passage(
                        doc_id=str(it.get("doc_id", i)),
                        title=str(it.get("title", "")),
                        text=str(it.get("text", "")),
                    )
                    for i, it in enumerate(items[:1000])
                ]
                cached_vecs: np.ndarray | None = None
                if vec_cache_path.exists():
                    loaded = np.load(vec_cache_path)
                    if loaded.shape[0] == len(passages):
                        cached_vecs = loaded
                vecs = self.retriever.add_passages(passages, vectors=cached_vecs)
                if vecs is not None and cached_vecs is None:
                    vec_cache_path.parent.mkdir(parents=True, exist_ok=True)
                    np.save(vec_cache_path, vecs)
            except Exception:
                pass

    async def startup(self) -> None:
        if self.settings.is_production and not self.settings.neuroroute_api_key.strip():
            logging.getLogger(__name__).warning(
                "NEUROROUTE_ENV=production without NEUROROUTE_API_KEY; endpoints are unauthenticated"
            )
        await self.repo.init()
        saved_bandit = await self.repo.load_bandit_state()
        if saved_bandit is not None:
            self.bandit.load_state(saved_bandit)
        # Warm MiniLM embedder & local RAG index in background thread so first request does not stall
        self._warmup_task = asyncio.create_task(asyncio.to_thread(self._warmup_sync))

    async def shutdown(self) -> None:
        await self.repo.save_bandit_state(self.bandit.to_state())
        await self.repo.close()
        await self.key_pool.close_all()

    def get_sse_queue(self, request_id: str) -> asyncio.Queue[SSENodeEvent]:
        if request_id not in self.sse_queues:
            self.sse_queues[request_id] = asyncio.Queue(maxsize=256)
        return self.sse_queues[request_id]


_app_state: AppState | None = None


def get_app_state() -> AppState:
    global _app_state
    if _app_state is None:
        _app_state = AppState()
    return _app_state


def set_app_state(state: AppState) -> None:
    global _app_state
    _app_state = state


def extract_api_key(request: Request) -> str:
    """Extract bearer/header API key (or SSE query param on /api/stream/)."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    header_key = request.headers.get("x-api-key", "").strip()
    if header_key:
        return header_key
    if request.url.path.startswith("/api/stream/"):
        return request.query_params.get("api_key", "").strip()
    return ""


_VALID_REQ_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


def generate_request_id() -> str:
    """Generate a cryptographically unguessable 144-bit URL-safe request identifier."""
    return secrets.token_urlsafe(18)


def is_valid_request_id(request_id: str) -> bool:
    """Validate that a client-supplied request_id has sufficient entropy and safe charset."""
    return bool(_VALID_REQ_ID_RE.fullmatch(request_id))


def sign_share_token(request_id: str) -> str:
    """Produce an HMAC share capability token for a receipt."""
    secret = get_app_state()._session_secret
    return hmac.new(secret, f"share:{request_id}".encode(), hashlib.sha256).hexdigest()[:32]


def verify_share_token(request_id: str, token: str | None) -> bool:
    """Verify an HMAC share capability token in constant time."""
    if not token:
        return False
    expected = sign_share_token(request_id)
    return hmac.compare_digest(token.strip(), expected)


def _client_ip_from_request(request: Request) -> str:
    cfg = get_app_state().settings
    direct = request.client.host if request.client else "unknown"
    if cfg.neuroroute_trusted_proxy_count > 0:
        xff = request.headers.get("x-forwarded-for", "").strip()
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                idx = max(0, len(parts) - cfg.neuroroute_trusted_proxy_count)
                return parts[idx]
    return str(direct)


def sign_session_cookie(sid: str) -> str:
    secret = get_app_state()._session_secret
    mac = hmac.new(secret, f"sid:{sid}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{sid}.{mac}"


def verify_session_cookie(raw: str | None) -> str | None:
    if not raw or "." not in raw:
        return None
    sid, mac = raw.rsplit(".", 1)
    if not sid or not re.fullmatch(r"[A-Za-z0-9_-]{16,48}", sid):
        return None
    secret = get_app_state()._session_secret
    expected = hmac.new(secret, f"sid:{sid}".encode(), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(mac, expected):
        return None
    return sid


def resolve_caller_owner(request: Request) -> tuple[str, str | None]:
    """Return (owner_ns, optional new_signed_sid_cookie) for ownership enforcement."""
    state = get_app_state()
    expected_key = state.settings.neuroroute_api_key.strip()
    provided_key = extract_api_key(request)
    if expected_key and provided_key and hmac.compare_digest(provided_key, expected_key):
        return f"key:{hashlib.sha256(provided_key.encode('utf-8')).hexdigest()[:16]}", None

    existing_sid = verify_session_cookie(request.cookies.get("nr_sid"))
    if existing_sid:
        return f"sid:{existing_sid}", None

    # No cookie yet: derive deterministic fallback from client IP so stateless clients keep access
    # to their own receipts while separate callers remain isolated.
    ip_hash = hashlib.sha256(_client_ip_from_request(request).encode("utf-8")).hexdigest()[:16]
    new_sid = secrets.token_urlsafe(16)
    return f"ip:{ip_hash}", sign_session_cookie(new_sid)


async def require_api_key(request: Request) -> str | None:
    """Enforce NEUROROUTE_API_KEY when configured; returns caller namespace hash or None."""
    state = get_app_state()
    expected = state.settings.neuroroute_api_key.strip()
    if not expected:
        return None
    provided = extract_api_key(request)
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return hashlib.sha256(provided.encode("utf-8")).hexdigest()[:16]
