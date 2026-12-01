"""NeuroRoute — API endpoint tests (FastAPI TestClient with mocked provider)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import AppState, set_app_state
from backend.api.main import create_app
from backend.core.config import Settings
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.types import DAGNode, NodeResult, NodeSignals, NodeStatus, NodeType, ProviderName


@pytest.fixture
def api_client(tmp_path) -> TestClient:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'api_test.db'}",
        neuroroute_rate_limit_rpm=100,
        neuroroute_api_key="",
    )
    state = AppState(settings=settings)

    async def fake_llm(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        return NodeResult(
            id=node.id,
            type=NodeType.LLM,
            status=NodeStatus.SUCCESS,
            latency_ms=35.0,
            tokens_in=20,
            tokens_out=10,
            shadow_cost=0.0001,
            output="42 is the answer.",
            provider=ProviderName.GOOGLE_AI,
            model_id="mock-gemini-flash",
            signals=NodeSignals(logprob_mean=-0.02),
        )

    async def fake_verify(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        return NodeResult(
            id=node.id,
            type=NodeType.VERIFY,
            status=NodeStatus.SUCCESS,
            latency_ms=25.0,
            output="42 is the answer.",
            provider=ProviderName.GROQ,
            model_id="mock-qwen",
            signals=NodeSignals(support=0.95),
        )

    state.executor = DAGExecutor(
        node_runners={NodeType.LLM: fake_llm, NodeType.VERIFY: fake_verify}
    )
    state.estimator = ComplexityEstimator(use_embeddings=False)
    state.orchestrator = NeuroRouteOrchestrator(
        executor=state.executor, estimator=state.estimator, use_bandit=True
    )
    set_app_state(state)

    app = create_app()
    with TestClient(app) as client:
        yield client


def test_health_and_router_state(api_client: TestClient) -> None:
    r = api_client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r2 = api_client.get("/api/router/state")
    assert r2.status_code == 200
    assert "bandit" in r2.json()


def test_native_route_and_feedback(api_client: TestClient) -> None:
    r = api_client.post(
        "/api/route",
        json={"messages": [{"role": "user", "content": "What is the capital of France?"}]},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["answer"] == "42 is the answer."
    req_id = data["request_id"]
    assert data["receipt"]["counterfactual"] is not None

    fb = api_client.post("/api/feedback", json={"request_id": req_id, "rating": "up"})
    assert fb.status_code == 200
    assert fb.json()["status"] == "recorded"

    recs = api_client.get("/api/receipts")
    assert recs.status_code == 200
    assert len(recs.json()) >= 1


def test_openai_compatible_completions_and_stream(api_client: TestClient) -> None:
    r = api_client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4o",
            "messages": [{"role": "user", "content": "Hello!"}],
            "stream": False,
        },
    )
    assert r.status_code == 200
    assert "X-NeuroRoute-Receipt-Id" in r.headers
    assert "X-NeuroRoute-Shadow-Cost" in r.headers
    body = r.json()
    assert body["choices"][0]["message"]["content"] == "42 is the answer."

    rs = api_client.post(
        "/v1/chat/completions",
        json={
            "model": "gpt-4o",
            "messages": [{"role": "user", "content": "Stream test"}],
            "stream": True,
        },
    )
    assert rs.status_code == 200
    assert "data: [DONE]" in rs.text


def test_policy_dial_endpoint(api_client: TestClient) -> None:
    r = api_client.post("/api/policy", json={"quality_bias": 0.9})
    assert r.status_code == 200
    assert r.json()["policy"]["quality_bias"] == 0.9


def test_bench_runs_listing(api_client: TestClient) -> None:
    r = api_client.get("/api/bench/runs")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
