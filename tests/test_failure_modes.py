"""NeuroRoute — Failure injection tests (429, timeouts, malformed provider JSON, failover)."""

from __future__ import annotations

import asyncio

import pytest

from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.types import DAGNode, NodeResult, NodeStatus, NodeType, ProviderName, Tier
from backend.providers.base import (
    CompletionRequest,
    CompletionResponse,
    ProviderAdapter,
    StreamChunk,
)
from backend.providers.key_pool import KeyPool


class Fake429Adapter(ProviderAdapter):
    name = ProviderName.GOOGLE_AI

    def __init__(self) -> None:
        super().__init__("fake", "https://example.com")

    def format_messages(self, messages):
        return messages

    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        return CompletionResponse(
            provider=self.name, model=request.model, error="[429] Rate limited"
        )

    async def stream(self, request: CompletionRequest):
        yield StreamChunk(error="[429] Rate limited", done=True)


class FakeHealthyAdapter(ProviderAdapter):
    name = ProviderName.GROQ

    def __init__(self) -> None:
        super().__init__("fake", "https://example.com")

    def format_messages(self, messages):
        return messages

    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        return CompletionResponse(
            content="Failover succeeded",
            tokens_in=10,
            tokens_out=5,
            model=request.model,
            provider=self.name,
            latency_ms=25.0,
        )

    async def stream(self, request: CompletionRequest):
        yield StreamChunk(content="Failover succeeded", done=True)


@pytest.mark.asyncio
async def test_key_pool_failover_on_429() -> None:
    pool = KeyPool()
    pool.register_provider(
        ProviderName.GOOGLE_AI,
        Fake429Adapter(),
        {"rpm": 100, "rpd": 1000},
        circuit_breaker_threshold=2,
    )
    pool.register_provider(
        ProviderName.GROQ,
        FakeHealthyAdapter(),
        {"rpm": 100, "rpd": 1000},
        circuit_breaker_threshold=2,
    )

    req = CompletionRequest(
        messages=[{"role": "user", "content": "hi"}], model="test", tier=Tier.T1
    )
    resp = await pool.execute(req, [ProviderName.GOOGLE_AI, ProviderName.GROQ])
    assert resp.ok
    assert resp.provider == ProviderName.GROQ
    assert resp.content == "Failover succeeded"


@pytest.mark.asyncio
async def test_orchestrator_degrades_gracefully_when_all_providers_fail() -> None:
    async def failing_llm(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        return NodeResult(
            id=node.id,
            type=NodeType.LLM,
            status=NodeStatus.ERROR,
            error="[429] Rate limited",
        )

    executor = DAGExecutor(node_runners={NodeType.LLM: failing_llm}, max_retries=1)
    orch = NeuroRouteOrchestrator(
        executor=executor, estimator=ComplexityEstimator(use_embeddings=False)
    )
    receipt = await orch.handle("Explain quantum computing")
    assert "provider_unavailable" in receipt.flags
    assert receipt.answer is not None
    assert "Replay mode" in receipt.answer


@pytest.mark.asyncio
async def test_executor_handles_timeout() -> None:
    async def slow_llm(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        await asyncio.sleep(2.0)
        return NodeResult(id=node.id, type=NodeType.LLM, status=NodeStatus.SUCCESS, output="late")

    executor = DAGExecutor(
        node_runners={NodeType.LLM: slow_llm}, default_timeout=0.05, max_retries=1
    )
    orch = NeuroRouteOrchestrator(
        executor=executor, estimator=ComplexityEstimator(use_embeddings=False)
    )
    receipt = await orch.handle("Hi")
    assert any(nr.status == NodeStatus.TIMEOUT for nr in receipt.node_results)
