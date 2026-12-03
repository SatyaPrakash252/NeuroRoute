"""NeuroRoute — Semantic cache.

Uses query embeddings (or normalized exact-text hash fallback when embeddings
are unavailable) to serve repeat/semantically-equivalent queries at T0 cost.
Enforces TTL expiry and max entry capacity (LRU eviction).
"""

from __future__ import annotations

import hashlib
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class CacheEntry:
    key: str
    query: str
    answer: str
    embedding: np.ndarray | None
    metadata: dict[str, Any]
    created_at: float
    hits: int = 0


class SemanticCache:
    """In-memory semantic cache with cosine similarity lookup, TTL, and LRU cap."""

    def __init__(
        self,
        similarity_threshold: float = 0.95,
        max_entries: int = 1000,
        ttl_seconds: float = 3600.0,
        enabled: bool = True,
    ) -> None:
        self.similarity_threshold = similarity_threshold
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self.enabled = enabled
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()
        self.total_lookups = 0
        self.total_hits = 0

    @staticmethod
    def _text_key(query: str, namespace: str = "global") -> str:
        norm = f"{namespace}::{' '.join(query.strip().lower().split())}"
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]

    def _evict_expired(self, now: float) -> None:
        expired = [k for k, v in self._entries.items() if now - v.created_at > self.ttl_seconds]
        for k in expired:
            del self._entries[k]

    def lookup(
        self,
        query: str,
        embedding: list[float] | np.ndarray | None = None,
        namespace: str = "global",
    ) -> CacheEntry | None:
        """Look up a query by exact normalized match or embedding cosine similarity."""
        if not self.enabled:
            return None

        self.total_lookups += 1
        now = time.monotonic()
        self._evict_expired(now)

        key = self._text_key(query, namespace=namespace)
        if key in self._entries:
            entry = self._entries[key]
            self._entries.move_to_end(key)
            entry.hits += 1
            self.total_hits += 1
            return entry

        if embedding is not None and self._entries:
            q_vec = np.asarray(embedding, dtype=np.float32)
            q_norm = float(np.linalg.norm(q_vec))
            if q_norm > 0:
                q_unit = q_vec / q_norm
                best_key: str | None = None
                best_sim = -1.0
                for k, entry in self._entries.items():
                    if (
                        entry.embedding is None
                        or entry.metadata.get("namespace", "global") != namespace
                    ):
                        continue
                    sim = float(np.dot(q_unit, entry.embedding))
                    if sim > best_sim:
                        best_sim = sim
                        best_key = k
                if best_key is not None and best_sim >= self.similarity_threshold:
                    entry = self._entries[best_key]
                    self._entries.move_to_end(best_key)
                    entry.hits += 1
                    self.total_hits += 1
                    return entry

        return None

    def put(
        self,
        query: str,
        answer: str,
        embedding: list[float] | np.ndarray | None = None,
        metadata: dict[str, Any] | None = None,
        namespace: str = "global",
    ) -> None:
        """Insert or refresh a cache entry."""
        if not self.enabled or not answer:
            return

        now = time.monotonic()
        self._evict_expired(now)

        norm_emb: np.ndarray | None = None
        if embedding is not None:
            vec = np.asarray(embedding, dtype=np.float32)
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                norm_emb = vec / norm

        key = self._text_key(query, namespace=namespace)
        if key in self._entries:
            del self._entries[key]
        while len(self._entries) >= self.max_entries:
            self._entries.popitem(last=False)

        entry_meta = dict(metadata or {})
        entry_meta["namespace"] = namespace
        self._entries[key] = CacheEntry(
            key=key,
            query=query,
            answer=answer,
            embedding=norm_emb,
            metadata=entry_meta,
            created_at=now,
        )

    @property
    def hit_rate(self) -> float:
        return self.total_hits / self.total_lookups if self.total_lookups > 0 else 0.0

    def stats(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "entries": len(self._entries),
            "max_entries": self.max_entries,
            "total_lookups": self.total_lookups,
            "total_hits": self.total_hits,
            "hit_rate": round(self.hit_rate, 4),
        }
