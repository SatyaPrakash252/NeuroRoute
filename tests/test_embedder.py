"""Tests for low-RAM quantized MiniLM embedder, NumPy RAG fallback, and Arena B3 replay."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from backend.core.embedder import QuantizedMiniLMEmbedder, load_text_embedder
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.replay import ReplayRecord, ReplayStore
from backend.core.types import Tier
from backend.nodes.retrieve import LocalRetriever, Passage


class _FakeTok:
    def enable_truncation(self, max_length: int) -> None:
        self.max_length = max_length

    def enable_padding(self) -> None:
        pass

    def encode(self, text: str) -> Any:
        n = 3 if "long" in text else 2
        return SimpleNamespace(
            ids=[101, 200, 102][:n],
            attention_mask=[1] * n,
            type_ids=[0] * n,
        )


class _FakeSession:
    def run(self, outputs: list[str], feed: dict[str, np.ndarray]) -> list[np.ndarray]:
        del outputs
        seq_len = feed["input_ids"].shape[1]
        hidden = np.zeros((1, seq_len, 384), dtype=np.float32)
        hidden[0, :, 0] = 3.0
        hidden[0, :, 1] = 4.0
        return [hidden]


def test_quantized_embedder_pools_and_normalizes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "model_quantized.onnx").write_bytes(b"fake")
    (tmp_path / "tokenizer.json").write_text("{}", encoding="utf-8")

    import onnxruntime as ort
    import tokenizers

    monkeypatch.setattr(tokenizers.Tokenizer, "from_file", staticmethod(lambda _p: _FakeTok()))
    monkeypatch.setattr(ort, "InferenceSession", lambda *a, **kw: _FakeSession())

    emb = QuantizedMiniLMEmbedder(tmp_path)
    vecs = list(emb.embed(["short", "long text"]))
    assert len(vecs) == 2
    assert vecs[0].shape == (384,)
    assert pytest.approx(float(np.linalg.norm(vecs[0])), rel=1e-5) == 1.0
    assert pytest.approx(float(vecs[0][0]), rel=1e-5) == 0.6
    assert pytest.approx(float(vecs[0][1]), rel=1e-5) == 0.8


def test_quantized_embedder_missing_files_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        QuantizedMiniLMEmbedder(tmp_path)


def test_load_text_embedder_prefers_env_then_fastembed_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "model_quantized.onnx").write_bytes(b"fake")
    (tmp_path / "tokenizer.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("NEUROROUTE_MINILM_DIR", str(tmp_path))

    import onnxruntime as ort
    import tokenizers

    monkeypatch.setattr(tokenizers.Tokenizer, "from_file", staticmethod(lambda _p: _FakeTok()))
    monkeypatch.setattr(ort, "InferenceSession", lambda *a, **kw: _FakeSession())

    emb = load_text_embedder()
    assert isinstance(emb, QuantizedMiniLMEmbedder)

    # Fallback to FastEmbed when env dir is empty and default dir missing
    monkeypatch.delenv("NEUROROUTE_MINILM_DIR", raising=False)
    monkeypatch.setattr("backend.core.embedder._DEFAULT_QUANTIZED_DIR", tmp_path / "missing")

    calls: list[dict[str, Any]] = []

    class _FakeTextEmbedding:
        def __init__(self, **kwargs: Any) -> None:
            calls.append(kwargs)
            if "enable_cpu_mem_arena" in kwargs:
                raise TypeError("unsupported kwarg")

    import fastembed

    monkeypatch.setattr(fastembed, "TextEmbedding", _FakeTextEmbedding)
    fb = load_text_embedder()
    assert isinstance(fb, _FakeTextEmbedding)
    assert len(calls) == 2


def test_retriever_numpy_cosine_small_corpus() -> None:
    ret = LocalRetriever()
    passages = [
        Passage(doc_id="1", title="VCU", text="Virginia Commonwealth University founded 1838"),
        Passage(doc_id="2", title="Other", text="Random unrelated entry"),
    ]
    vecs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)
    ret.add_passages(passages, vectors=vecs)
    assert ret._index is None
    assert ret._vectors is not None

    class _MockEmb:
        def embed(self, texts: list[str], batch_size: int = 32) -> list[np.ndarray]:
            del texts, batch_size
            return [np.array([0.99, 0.01, 0.0], dtype=np.float32)]

    ret._embedder = _MockEmb()
    hits = ret.search("VCU", top_k=1)
    assert len(hits) == 1
    assert hits[0][0].doc_id == "1"


@pytest.mark.asyncio
async def test_replay_mode_prefers_b3_for_forced_t3_arena(tmp_path: Path) -> None:
    store = ReplayStore(results_dir=tmp_path)
    store._loaded = True
    b6_rec = ReplayRecord(
        query_id="q1",
        query="Compute 2+2",
        answer="4 (B6)",
        system_id="B6",
        template_used="T1_small",
        shadow_cost=0.0001,
        latency_ms=400.0,
        tokens_total=40,
        confidence=0.95,
        abstained=False,
        source_file="b6_test.json",
        run_id="r1",
        git_commit="abc1234",
    )
    b3_rec = ReplayRecord(
        query_id="q1",
        query="Compute 2+2",
        answer="4 (B3)",
        system_id="B3",
        template_used="T3_large_verify",
        shadow_cost=0.0042,
        latency_ms=3200.0,
        tokens_total=450,
        confidence=0.98,
        abstained=False,
        source_file="b3_test.json",
        run_id="r2",
        git_commit="abc1234",
    )
    store._records = [b6_rec, b3_rec]

    from backend.core.executor import DAGExecutor

    orch = NeuroRouteOrchestrator(executor=DAGExecutor(node_runners={}), replay_store=store)
    res_nr = await orch.handle(query="Compute 2+2", replay=True)
    res_fx = await orch.handle(query="Compute 2+2", replay=True, force_template="T3_large_verify")
    assert res_nr.plans[-1].template_id == "T1_small"
    assert res_fx.plans[-1].template_id == Tier.T3.value + "_large_verify" or "B3" in (
        res_fx.node_results[0].model_id or ""
    )
    assert res_fx.totals.shadow_cost > res_nr.totals.shadow_cost
