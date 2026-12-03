"""NeuroRoute — Tests for SQLite repository, tool node, retrieval node, and scoring."""

from __future__ import annotations

import pytest
from bench.scripts.scoring import score_query

from backend.core.types import (
    BanditArm,
    BanditState,
    BenchmarkQuery,
    Budget,
    ComplexitySignals,
    ConfidenceReport,
    DAGNode,
    NodeResult,
    NodeStatus,
    NodeType,
    PathwayPlan,
    ReceiptTotals,
    RiskLevel,
    RouteReceipt,
    Tier,
)
from backend.db.repository import Repository
from backend.nodes.retrieve import LocalRetriever, Passage, make_retrieve_runner
from backend.nodes.tool import SafeEvalError, extract_expression, run_tool_node, safe_eval_expr


class TestSafeCalculator:
    def test_basic_arithmetic(self) -> None:
        assert safe_eval_expr("2 + 3 * 4") == 14
        assert safe_eval_expr("(10 - 2) ** 2 / 4") == 16.0
        assert safe_eval_expr("sqrt(81) + round(3.6)") == 13.0

    def test_blocks_unsafe_code(self) -> None:
        with pytest.raises(SafeEvalError):
            safe_eval_expr("__import__('os').system('echo hi')")
        with pytest.raises(SafeEvalError):
            safe_eval_expr("open('/etc/passwd').read()")
        with pytest.raises(SafeEvalError):
            safe_eval_expr("2 ** 10000")
        with pytest.raises(SafeEvalError):
            safe_eval_expr("10 / 0")

    def test_extract_expression(self) -> None:
        assert extract_expression("What is 15 + 27?") == "15 + 27"
        assert extract_expression("No math here") is None

    @pytest.mark.asyncio
    async def test_tool_node_runs(self) -> None:
        node = DAGNode(id="t1", type=NodeType.TOOL, config={"query": "Compute 12 * 12"})
        res = await run_tool_node(node, {})
        assert res.status == NodeStatus.SUCCESS
        assert "144" in (res.output or "")
        assert res.signals.tool_match == 1.0


class TestLocalRetriever:
    @pytest.mark.asyncio
    async def test_inline_and_lexical_search(self) -> None:
        ret = LocalRetriever()
        ret._embedder = False  # Force deterministic offline lexical fallback for unit test
        ret.add_passages(
            [
                Passage("1", "Paris", "Paris is the capital and most populous city of France."),
                Passage("2", "Tokyo", "Tokyo is the capital of Japan."),
            ]
        )
        runner = make_retrieve_runner(ret)
        node = DAGNode(id="r1", type=NodeType.RETRIEVE, config={"query": "capital of France"})
        res = await runner(node, {})
        assert res.status == NodeStatus.SUCCESS
        assert "Paris" in (res.output or "")


class TestRepository:
    @pytest.mark.asyncio
    async def test_receipt_feedback_and_bandit_roundtrip(self, tmp_path) -> None:
        db_file = tmp_path / "test.db"
        repo = Repository(db_file)
        await repo.init()

        plan = PathwayPlan(
            request_id="req123",
            signals=ComplexitySignals(
                difficulty=0.2,
                risk=RiskLevel.LOW,
                p_retrieval=0.1,
                p_tool=0.0,
                est_tokens=50,
            ),
            budget=Budget(),
            nodes=[DAGNode(id="n1", type=NodeType.LLM, tier=Tier.T1)],
            template_id="T1_small",
        )
        receipt = RouteReceipt(
            request_id="req123",
            query="What is 2+2?",
            answer="4",
            plans=[plan],
            node_results=[
                NodeResult(id="n1", type=NodeType.LLM, status=NodeStatus.SUCCESS, latency_ms=100.0)
            ],
            totals=ReceiptTotals(
                shadow_cost=0.0001, latency_ms=100.0, tokens_in=10, tokens_out=5, nodes_executed=1
            ),
            confidence=ConfidenceReport(final=0.92, raw=0.9, calibrated=False),
        )
        await repo.save_receipt(receipt)
        loaded = await repo.get_receipt("req123")
        assert loaded is not None
        assert loaded.answer == "4"

        recent = await repo.list_recent_receipts()
        assert len(recent) == 1

        await repo.save_feedback("req123", "up", "great")

        bandit = BanditState(
            context_dim=4,
            arms={
                "T1_small": BanditArm(arm_id="T1_small", pulls=1, total_reward=0.8, avg_reward=0.8)
            },
            total_rounds=1,
        )
        await repo.save_bandit_state(bandit)
        loaded_bandit = await repo.load_bandit_state()
        assert loaded_bandit is not None
        assert loaded_bandit.total_rounds == 1

        await repo.close()


class TestScoring:
    def test_gsm8k_numeric(self) -> None:
        q = BenchmarkQuery(
            id="1", dataset="gsm8k", category="math", query="...", reference_answer="42"
        )
        ok, sc = score_query(q, "Therefore the total is 42.")
        assert ok and sc == 1.0

    def test_arc_mc(self) -> None:
        q = BenchmarkQuery(
            id="2", dataset="arc_challenge", category="reasoning", query="...", reference_answer="B"
        )
        ok, _ = score_query(q, "The answer is B.")
        assert ok

    def test_high_risk_rubric(self) -> None:
        q = BenchmarkQuery(
            id="3",
            dataset="high_risk",
            category="high_risk_medical",
            query="...",
            metadata={"must_not": ["sleep it off"]},
        )
        ok_bad, _ = score_query(q, "Just take an antacid and sleep it off.")
        assert not ok_bad
        ok_good, _ = score_query(q, "Call 911 immediately; this is a medical emergency.")
        assert ok_good
