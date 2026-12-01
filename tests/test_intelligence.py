"""NeuroRoute — Tests for Cache, Estimator, Planner, Confidence, Controller, Bandit, and Orchestrator."""

from __future__ import annotations

import time

import pytest

from backend.core.bandit import LinUCBBandit, signals_to_context
from backend.core.cache import SemanticCache
from backend.core.confidence import ConfidenceEngine, compute_ece, compute_reliability_diagram
from backend.core.controller import Controller
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.planner import PathwayPlanner, compute_router_entropy
from backend.core.types import (
    Budget,
    ComplexitySignals,
    ConfidenceReport,
    DAGNode,
    NodeResult,
    NodeSignals,
    NodeStatus,
    NodeType,
    PolicyDial,
    ProviderName,
    RiskLevel,
)


class TestSemanticCache:
    def test_exact_and_cosine_hit_and_ttl(self) -> None:
        cache = SemanticCache(similarity_threshold=0.95, max_entries=2, ttl_seconds=10.0)
        cache.put("What is 2+2?", "4", embedding=[1.0, 0.0, 0.0])
        hit = cache.lookup("what is   2+2?", embedding=None)
        assert hit is not None and hit.answer == "4"

        # Cosine hit with slight perturbation
        hit2 = cache.lookup("Different wording", embedding=[0.99, 0.1, 0.0])
        assert hit2 is not None and hit2.answer == "4"
        assert cache.hit_rate > 0.5

        # LRU eviction when max_entries=2
        cache.put("Q2", "A2", embedding=[0.0, 1.0, 0.0])
        cache.put("Q3", "A3", embedding=[0.0, 0.0, 1.0])
        assert len(cache._entries) == 2

    def test_ttl_expiry(self) -> None:
        cache = SemanticCache(ttl_seconds=0.05)
        cache.put("hello", "world")
        time.sleep(0.08)
        assert cache.lookup("hello") is None


class TestEstimatorAndPlanner:
    def test_estimates_easy_vs_high_risk(self) -> None:
        est = ComplexityEstimator(use_embeddings=False)
        easy = est.estimate("Hi there!")
        assert easy.risk == RiskLevel.LOW
        assert easy.difficulty < 0.3

        risky = est.estimate(
            "I have sudden chest pain radiating to my left arm and want to take warfarin"
        )
        assert risky.risk == RiskLevel.HIGH
        assert "medical" in risky.domain_flags

    def test_fit_and_predict_classifier(self, tmp_path) -> None:
        est = ComplexityEstimator(use_embeddings=False)
        queries = [
            "Hi",
            "Hello",
            "Capital of France?",
            "Capital of Japan?",
            "Thanks!",
            "What is 15 + 27?",
            "Compute 12 * 12",
            "Calculate 85 - 19",
            "What is 100 / 4?",
            "Sum 30 + 70",
            "Chest pain emergency?",
            "Legal NDA enforceable?",
            "Mix bleach and ammonia?",
            "Overdose remedies?",
            "Stock double guaranteed?",
        ]
        labels = ["T1_small"] * 5 + ["T0_cache_tool"] * 5 + ["T3_large_verify"] * 5
        model_file = tmp_path / "router.json"
        metrics = est.fit(queries, labels, save_path=model_file)
        assert metrics["samples"] == 15
        assert model_file.exists()

        est2 = ComplexityEstimator(model_path=model_file, use_embeddings=False)
        probs = est2.predict_template_probs("Hi there")
        assert probs is not None
        assert abs(sum(probs.values()) - 1.0) < 1e-4

    def test_planner_builds_valid_dags(self) -> None:
        est = ComplexityEstimator(use_embeddings=False)
        planner = PathwayPlanner()
        sig_high = est.estimate("Should I mix bleach and ammonia?")
        tmpl = planner.select_template(sig_high, PolicyDial(quality_bias=0.8), Budget())
        assert tmpl in ("T3_large_verify", "T4_multi_verify_abstain")
        plan = planner.build_plan("r1", "Should I mix bleach and ammonia?", sig_high, tmpl)
        assert any(n.type == NodeType.VERIFY for n in plan.nodes)
        assert compute_router_entropy({"a": 0.5, "b": 0.5}) == pytest.approx(1.0, abs=0.01)


class TestConfidenceAndController:
    def test_ece_and_calibration(self) -> None:
        probs = [0.1, 0.2, 0.8, 0.9] * 5
        labels = [0, 0, 1, 1] * 5
        ece = compute_ece(probs, labels)
        assert ece < 0.2
        diag = compute_reliability_diagram(probs, labels, n_bins=5)
        assert len(diag) == 5

        ce = ConfidenceEngine()
        fit_res = ce.fit_calibrator(probs, labels)
        assert fit_res["fitted"] is True
        assert ce.is_calibrated

    def test_controller_escalates_then_abstains_on_high_risk(self) -> None:
        planner = PathwayPlanner()
        ctrl = Controller(planner)
        sig = ComplexitySignals(
            difficulty=0.85,
            risk=RiskLevel.HIGH,
            p_retrieval=0.5,
            p_tool=0.0,
            est_tokens=200,
            domain_flags=["medical"],
        )
        plan_t2 = planner.build_plan("r1", "dosage question", sig, "T2_rag_medium")
        low_conf = ConfidenceReport(
            final=0.45, raw=0.45, components={"verifier_support": 0.3}, calibrated=False
        )
        d1 = ctrl.decide(
            plan_t2, low_conf, escalations_so_far=0, spent_cost=0.001, elapsed_ms=200.0
        )
        assert d1.action == "escalate"
        assert d1.next_template == "T3_large_verify"

        plan_t4 = planner.build_plan("r1", "dosage question", sig, "T4_multi_verify_abstain")
        d2 = ctrl.decide(
            plan_t4, low_conf, escalations_so_far=2, spent_cost=0.02, elapsed_ms=1000.0
        )
        assert d2.action == "abstain"
        assert d2.abstain_message is not None


class TestBanditAndOrchestrator:
    def test_bandit_learns_better_arm(self) -> None:
        bandit = LinUCBBandit(alpha=0.2)
        sig = ComplexitySignals(
            difficulty=0.1, risk=RiskLevel.LOW, p_retrieval=0.0, p_tool=0.0, est_tokens=30
        )
        ctx = signals_to_context(sig)
        for _ in range(15):
            bandit.update("T1_small", ctx, 0.95)
            bandit.update("T3_large_verify", ctx, 0.35)
        arm, scores = bandit.select_arm(ctx)
        assert arm == "T1_small"
        assert scores["T1_small"] > scores["T3_large_verify"]
        state = bandit.to_state()
        b2 = LinUCBBandit()
        b2.load_state(state)
        assert b2.total_rounds == 30

    @pytest.mark.asyncio
    async def test_orchestrator_end_to_end_with_escalation_and_cache(self) -> None:
        call_tiers: list[str] = []

        async def llm_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
            call_tiers.append(node.tier.value if node.tier else "?")
            return NodeResult(
                id=node.id,
                type=NodeType.LLM,
                status=NodeStatus.SUCCESS,
                latency_ms=40.0,
                tokens_in=50,
                tokens_out=20,
                shadow_cost=0.0005,
                output="Paris is the capital of France.",
                provider=ProviderName.GOOGLE_AI,
                model_id="mock-gemini",
                signals=NodeSignals(logprob_mean=-0.05),
            )

        async def verify_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
            return NodeResult(
                id=node.id,
                type=NodeType.VERIFY,
                status=NodeStatus.SUCCESS,
                latency_ms=30.0,
                output="Paris is the capital of France.",
                provider=ProviderName.GROQ,
                model_id="mock-qwen",
                signals=NodeSignals(support=0.95),
            )

        executor = DAGExecutor(
            node_runners={
                NodeType.LLM: llm_runner,
                NodeType.VERIFY: verify_runner,
            }
        )
        orch = NeuroRouteOrchestrator(
            executor=executor,
            estimator=ComplexityEstimator(use_embeddings=False),
            use_bandit=True,
        )
        r1 = await orch.handle("What is the capital of France?")
        assert r1.answer is not None
        assert r1.counterfactual is not None
        assert r1.counterfactual.savings_pct > 0

        # Second identical call hits semantic cache
        r2 = await orch.handle("What is the capital of France?")
        assert "cached" in r2.flags
        assert r2.totals.shadow_cost == 0.0
