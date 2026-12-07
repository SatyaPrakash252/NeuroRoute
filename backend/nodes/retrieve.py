"""NeuroRoute — RAG retrieval node (FAISS-cpu + FastEmbed MiniLM).

Indexes a local document corpus (HotpotQA/TriviaQA paragraphs + custom docs)
into an in-process FAISS IndexFlatIP (cosine similarity over normalized vectors).
Gracefully falls back to keyword TF-IDF/overlap scoring if fastembed or faiss
cannot initialize (e.g., offline / low-RAM unit tests).
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from backend.core.types import (
    DAGNode,
    NodeResult,
    NodeSignals,
    NodeStatus,
    NodeType,
    ProviderName,
)

logger = logging.getLogger(__name__)


@dataclass
class Passage:
    doc_id: str
    title: str
    text: str


class LocalRetriever:
    """In-process vector retriever using FastEmbed + FAISS with lexical fallback."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        embedder_getter: Any = None,
    ) -> None:
        self.model_name = model_name
        self._embedder_getter = embedder_getter
        self._passages: list[Passage] = []
        self._embedder: Any = None
        self._index: Any = None
        self._vectors: np.ndarray | None = None

    def _get_embedder(self) -> Any:
        if self._embedder_getter is not None:
            shared = self._embedder_getter()
            if shared is not None:
                return shared
        if self._embedder is None:
            try:
                from fastembed import TextEmbedding

                try:
                    self._embedder = TextEmbedding(model_name=self.model_name, threads=1)
                except TypeError:
                    self._embedder = TextEmbedding(model_name=self.model_name)
            except Exception as exc:
                logger.warning("FastEmbed unavailable, using lexical retrieval fallback: %s", exc)
                self._embedder = False
        return self._embedder if self._embedder is not False else None

    def embed_texts(self, texts: list[str]) -> np.ndarray | None:
        embedder = self._get_embedder()
        if embedder is None or not texts:
            return None
        try:
            raw_iter = embedder.embed(texts, batch_size=32)
        except TypeError:
            raw_iter = embedder.embed(texts)
        vecs = np.array(list(raw_iter), dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        normalized: np.ndarray = vecs / norms
        return normalized

    def add_passages(
        self, passages: list[Passage], vectors: np.ndarray | None = None
    ) -> np.ndarray | None:
        """Index a list of passages, optionally using precomputed normalized vectors."""
        if not passages:
            return None
        self._passages.extend(passages)
        texts = [f"{p.title}: {p.text}" if p.title else p.text for p in passages]
        vecs = vectors if vectors is not None else self.embed_texts(texts)
        if vecs is not None:
            try:
                import faiss

                dim = vecs.shape[1]
                if self._index is None:
                    self._index = faiss.IndexFlatIP(dim)
                self._index.add(vecs)
            except Exception as exc:
                logger.warning("FAISS unavailable, using numpy cosine fallback: %s", exc)
                self._vectors = vecs if self._vectors is None else np.vstack([self._vectors, vecs])
        return vecs

    def search(self, query: str, top_k: int = 3) -> list[tuple[Passage, float]]:
        """Return top-k (Passage, similarity_score) pairs."""
        if not self._passages:
            return []

        q_vecs = self.embed_texts([query])
        if q_vecs is not None and self._index is not None:
            scores, idxs = self._index.search(q_vecs, min(top_k, len(self._passages)))
            results: list[tuple[Passage, float]] = []
            for score, idx in zip(scores[0], idxs[0], strict=False):
                if 0 <= idx < len(self._passages):
                    results.append((self._passages[int(idx)], float(score)))
            return results

        if q_vecs is not None and self._vectors is not None:
            sims = (self._vectors @ q_vecs[0]).tolist()
            ranked = sorted(enumerate(sims), key=lambda x: x[1], reverse=True)[:top_k]
            return [(self._passages[i], float(s)) for i, s in ranked]

        # Lexical Jaccard fallback
        q_tokens = set(re.findall(r"\w+", query.lower()))
        scored: list[tuple[int, float]] = []
        for i, p in enumerate(self._passages):
            p_tokens = set(re.findall(r"\w+", f"{p.title} {p.text}".lower()))
            if not q_tokens or not p_tokens:
                scored.append((i, 0.0))
            else:
                inter = len(q_tokens & p_tokens)
                scored.append((i, inter / max(1, len(q_tokens))))
        scored.sort(key=lambda x: x[1], reverse=True)
        return [(self._passages[i], float(s)) for i, s in scored[:top_k]]


def make_retrieve_runner(retriever: LocalRetriever) -> Any:
    """Create a retrieval node runner bound to a LocalRetriever."""

    async def run_retrieve_node(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        start = time.monotonic()
        query = str(node.config.get("query", ""))
        top_k = int(node.config.get("top_k", 3))

        # Allow inline passages passed in benchmark/test queries
        inline_context = node.config.get("inline_context")
        if inline_context:
            latency_ms = (time.monotonic() - start) * 1000
            return NodeResult(
                id=node.id,
                type=NodeType.RETRIEVE,
                status=NodeStatus.SUCCESS,
                latency_ms=latency_ms,
                output=str(inline_context),
                provider=ProviderName.LOCAL,
                model_id="inline-context",
                signals=NodeSignals(entailment=0.85),
            )

        hits = retriever.search(query, top_k=top_k)
        latency_ms = (time.monotonic() - start) * 1000
        if not hits:
            return NodeResult(
                id=node.id,
                type=NodeType.RETRIEVE,
                status=NodeStatus.SKIPPED,
                latency_ms=latency_ms,
                output="No relevant passages found in local index.",
                provider=ProviderName.LOCAL,
                model_id="faiss-minilm",
                signals=NodeSignals(),
            )

        formatted = "\n\n".join(
            f"[{i + 1}] ({p.title}) {p.text}" for i, (p, _score) in enumerate(hits)
        )
        top_score = max(0.0, min(1.0, hits[0][1]))
        return NodeResult(
            id=node.id,
            type=NodeType.RETRIEVE,
            status=NodeStatus.SUCCESS,
            latency_ms=latency_ms,
            output=formatted,
            provider=ProviderName.LOCAL,
            model_id="faiss-minilm",
            signals=NodeSignals(entailment=top_score),
        )

    return run_retrieve_node
