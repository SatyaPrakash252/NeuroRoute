"""NeuroRoute — API dependencies & shared application state."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import numpy as np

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
        self.retriever = LocalRetriever()
        self.cache = SemanticCache(
            similarity_threshold=self.settings.semantic_cache_similarity_threshold,
            max_entries=self.settings.semantic_cache_max_entries,
            ttl_seconds=float(self.settings.semantic_cache_ttl_seconds),
            enabled=self.settings.semantic_cache_enabled,
        )

        artifacts_dir = PROJECT_ROOT / "bench" / "artifacts"
        router_model = artifacts_dir / "router_model.pkl"
        calibrator_file = artifacts_dir / "calibrator.pkl"

        self.estimator = ComplexityEstimator(
            model_path=router_model if router_model.exists() else None,
            use_embeddings=True,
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
