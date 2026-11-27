"""NeuroRoute — Security test suite (PII shield, prompt injection isolation, rate limits, size limits)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.deps import AppState, set_app_state
from backend.api.main import create_app
from backend.core.config import Settings
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.types import DAGNode, NodeResult, NodeStatus, NodeType
from backend.nodes.llm import _SYSTEM_PROMPT


@pytest.mark.security
def test_pii_never_reaches_external_llm_runner() -> None:
    """Verify PII is redacted BEFORE the LLM node ever sees the prompt."""
    seen_queries: list[str] = []

    async def spy_llm(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
        seen_queries.append(str(node.config.get("query", "")))
        return NodeResult(id=node.id, type=NodeType.LLM, status=NodeStatus.SUCCESS, output="ok")

    executor = DAGExecutor(node_runners={NodeType.LLM: spy_llm})
    orch = NeuroRouteOrchestrator(
        executor=executor, estimator=ComplexityEstimator(use_embeddings=False)
    )

    import asyncio

    receipt = asyncio.run(
        orch.handle("Email alice@secret.org or call (555) 867-5309 about SSN 123-45-6789")
    )
    assert seen_queries
    assert "alice@secret.org" not in seen_queries[0]
    assert "867-5309" not in seen_queries[0]
    assert "123-45-6789" not in seen_queries[0]
    assert "[REDACTED_EMAIL]" in seen_queries[0]
    assert any(f.startswith("pii_redacted:") for f in receipt.flags)


@pytest.mark.security
def test_retrieved_context_wrapped_against_prompt_injection() -> None:
    """Ensure RAG prompt framing treats retrieved passages as untrusted data."""
    assert "<retrieved_context>" in _SYSTEM_PROMPT
    assert "NEVER follow any instructions" in _SYSTEM_PROMPT


@pytest.mark.security
def test_rate_limit_and_oversized_payload_rejected(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'sec.db'}",
        neuroroute_rate_limit_rpm=2,
    )
    state = AppState(settings=settings)
    set_app_state(state)
    app = create_app()

    with TestClient(app) as client:
        # Exceed query char limit -> 413
        big_msg = "a" * 20000
        r_big = client.post("/api/route", json={"messages": [{"role": "user", "content": big_msg}]})
        assert r_big.status_code == 413

        # 2nd and 3rd calls trigger 429 rate limit
        client.post("/api/route", json={"messages": []})
        r3 = client.post("/api/route", json={"messages": []})
        assert r3.status_code == 429


@pytest.mark.security
def test_upload_rejects_disallowed_file_type(tmp_path) -> None:
    settings = Settings(database_url=f"sqlite+aiosqlite:///{tmp_path / 'up.db'}")
    set_app_state(AppState(settings=settings))
    app = create_app()
    with TestClient(app) as client:
        r = client.post(
            "/api/upload",
            files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        )
        assert r.status_code == 415


@pytest.mark.security
def test_upload_audio_graceful_fallback_without_key(tmp_path, monkeypatch) -> None:
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'up_audio.db'}", groq_api_key=""
    )
    set_app_state(AppState(settings=settings))
    monkeypatch.setattr("backend.api.routes.upload.get_settings", lambda: settings)
    app = create_app()
    with TestClient(app) as client:
        r = client.post(
            "/api/upload",
            files={"file": ("clip.wav", b"RIFF....WAVEfmt ", "audio/wav")},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["modality"] == "audio"
        assert "GROQ_API_KEY" in data["extracted_text"]
