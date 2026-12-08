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
    runs = r.json()
    assert isinstance(runs, list)
    if runs:
        fname = runs[0]["file"]
        ra = api_client.get(f"/api/bench/runs/{fname}/analysis")
        assert ra.status_code == 200
        body = ra.json()
        assert "categories" in body
        assert "reliability_bins" in body


def test_force_template_and_shareable_receipt(api_client: TestClient) -> None:
    bad = api_client.post(
        "/api/route",
        json={
            "messages": [{"role": "user", "content": "Hi"}],
            "force_template": "T99_invalid",
        },
    )
    assert bad.status_code == 400

    r = api_client.post(
        "/api/route",
        json={
            "messages": [{"role": "user", "content": "What is the capital of France?"}],
            "force_template": "T3_large_verify",
            "budget": {"max_shadow_cost": 0.5, "max_latency_ms": 15000, "max_escalations": 0},
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["receipt"]["plans"][0]["template_id"] == "T3_large_verify"

    req_id = data["request_id"]
    fetched = api_client.get(f"/api/receipts/{req_id}")
    assert fetched.status_code == 200
    assert fetched.json()["request_id"] == req_id

    missing = api_client.get("/api/receipts/does-not-exist-123")
    assert missing.status_code == 404


def test_replay_mode_and_provider_unavailable_fallback(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'replay.db'}",
        neuroroute_rate_limit_rpm=50,
        neuroroute_api_key="",
    )
    state = AppState(settings=settings)

    async def failing_llm(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        return NodeResult(
            id=node.id,
            type=NodeType.LLM,
            status=NodeStatus.ERROR,
            error="Simulated 429 exhaustion",
        )

    state.executor = DAGExecutor(node_runners={NodeType.LLM: failing_llm}, max_retries=0)
    state.estimator = ComplexityEstimator(use_embeddings=False)
    state.orchestrator = NeuroRouteOrchestrator(executor=state.executor, estimator=state.estimator)
    set_app_state(state)

    with TestClient(create_app(settings=settings)) as client:
        # Explicit replay mode replays real stored run
        rep = client.post(
            "/api/route",
            json={
                "messages": [{"role": "user", "content": "What is 144 divided by 12?"}],
                "replay": True,
            },
        )
        assert rep.status_code == 200
        rep_data = rep.json()
        assert "replayed" in rep_data["receipt"]["flags"]
        assert "[Replay from" in rep_data["answer"]
        assert len(rep_data["receipt"]["plans"][0]["nodes"]) >= 1
        assert len(rep_data["receipt"]["node_results"]) == len(
            rep_data["receipt"]["plans"][0]["nodes"]
        )

        # Automatic fallback to replay when live providers all fail
        fb = client.post(
            "/api/route",
            json={"messages": [{"role": "user", "content": "What is 144 divided by 12?"}]},
        )
        assert fb.status_code == 200
        fb_flags = fb.json()["receipt"]["flags"]
        assert "provider_unavailable" in fb_flags
        assert "replayed" in fb_flags

        # Forced B3 Arena baseline falls back to B3 recorded run rather than duplicating B6
        fb_b3 = client.post(
            "/api/route",
            json={
                "messages": [{"role": "user", "content": "What is 144 divided by 12?"}],
                "force_template": "T3_large_verify",
            },
        )
        assert fb_b3.status_code == 200
        assert "replayed" in fb_b3.json()["receipt"]["flags"]
        assert "(B3," in fb_b3.json()["answer"]

        # Unmatched prompt in Replay mode must NOT substitute an unrelated math record
        unmatched = client.post(
            "/api/route",
            json={"messages": [{"role": "user", "content": "work going ?"}], "replay": True},
        )
        assert unmatched.status_code == 200
        unmatched_data = unmatched.json()
        assert "no_stored_match" in unmatched_data["receipt"]["flags"]
        assert "144 divided by 12" not in unmatched_data["answer"]


def test_cors_exposes_neuroroute_telemetry_headers(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'cors_test.db'}",
        neuroroute_cors_origins="https://demo.example.com",
        neuroroute_api_key="",
    )
    set_app_state(AppState(settings=settings))
    with TestClient(create_app(settings=settings)) as client:
        res = client.get(
            "/health",
            headers={"Origin": "https://demo.example.com"},
        )
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == "https://demo.example.com"
        exposed = res.headers.get("access-control-expose-headers", "")
        assert "X-NeuroRoute-Receipt-Id" in exposed
        assert "X-NeuroRoute-Template" in exposed
