"""NeuroRoute — Tests for the DAG executor."""

from __future__ import annotations

import asyncio

import pytest

from backend.core.executor import DAGExecutor
from backend.core.types import (
    Budget,
    ComplexitySignals,
    DAGNode,
    NodeResult,
    NodeSignals,
    NodeStatus,
    NodeType,
    PathwayPlan,
    RiskLevel,
    Tier,
)

# ---------------------------------------------------------------------------
# Fixtures: mock node runners
# ---------------------------------------------------------------------------


async def mock_llm_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
    """Simulates a fast LLM call."""
    await asyncio.sleep(0.01)  # Simulate latency
    return NodeResult(
        id=node.id,
        type=node.type,
        status=NodeStatus.SUCCESS,
        latency_ms=50.0,
        tokens_in=100,
        tokens_out=50,
        shadow_cost=0.001,
        output="This is a test answer.",
        model_id="test-model",
    )


async def mock_retrieve_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
    """Simulates retrieval."""
    await asyncio.sleep(0.01)
    return NodeResult(
        id=node.id,
        type=node.type,
        status=NodeStatus.SUCCESS,
        latency_ms=20.0,
        output="Retrieved context: some relevant text.",
    )


async def mock_verify_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
    """Simulates verification."""
    await asyncio.sleep(0.01)
    return NodeResult(
        id=node.id,
        type=node.type,
        status=NodeStatus.SUCCESS,
        latency_ms=80.0,
        tokens_in=200,
        tokens_out=30,
        shadow_cost=0.002,
        output="Verified: the answer is correct.",
        signals=NodeSignals(support=0.95),
    )


async def mock_failing_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
    """Simulates a failing node."""
    return NodeResult(
        id=node.id,
        type=node.type,
        status=NodeStatus.ERROR,
        error="Simulated failure",
    )


async def mock_timeout_runner(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
    """Simulates a timeout."""
    await asyncio.sleep(10)  # Will be cancelled by executor timeout
    return NodeResult(id=node.id, type=node.type, status=NodeStatus.SUCCESS)


def _make_plan(nodes: list[DAGNode], template_id: str = "test") -> PathwayPlan:
    """Helper to create a plan with standard defaults."""
    return PathwayPlan(
        signals=ComplexitySignals(
            difficulty=0.5,
            risk=RiskLevel.LOW,
            p_retrieval=0.0,
            p_tool=0.0,
            est_tokens=100,
        ),
        budget=Budget(max_shadow_cost=1.0, max_latency_ms=10000.0, max_escalations=2),
        nodes=nodes,
        template_id=template_id,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestDAGExecutor:
    """Test DAG execution with various graph topologies."""

    @pytest.mark.asyncio
    async def test_single_node(self) -> None:
        """Execute a single LLM node."""
        executor = DAGExecutor(
            node_runners={NodeType.LLM: mock_llm_runner},
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T1),
            ]
        )

        result = await executor.execute(plan)
        assert "llm1" in result.node_results
        assert result.node_results["llm1"].status == NodeStatus.SUCCESS
        assert result.final_output == "This is a test answer."
        assert result.totals.nodes_executed == 1

    @pytest.mark.asyncio
    async def test_sequential_nodes(self) -> None:
        """Execute nodes in sequence: retrieve → llm."""
        executor = DAGExecutor(
            node_runners={
                NodeType.RETRIEVE: mock_retrieve_runner,
                NodeType.LLM: mock_llm_runner,
            },
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="ret1", type=NodeType.RETRIEVE),
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T2, depends_on=["ret1"]),
            ]
        )

        result = await executor.execute(plan)
        assert len(result.node_results) == 2
        assert result.node_results["ret1"].status == NodeStatus.SUCCESS
        assert result.node_results["llm1"].status == NodeStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_parallel_nodes(self) -> None:
        """Execute independent nodes in parallel: retrieve ∥ llm."""
        executor = DAGExecutor(
            node_runners={
                NodeType.RETRIEVE: mock_retrieve_runner,
                NodeType.LLM: mock_llm_runner,
            },
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="ret1", type=NodeType.RETRIEVE),
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T1),
            ]
        )

        result = await executor.execute(plan)
        assert len(result.node_results) == 2
        # Both should succeed
        assert result.node_results["ret1"].status == NodeStatus.SUCCESS
        assert result.node_results["llm1"].status == NodeStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_diamond_dag(self) -> None:
        """Execute a diamond DAG: retrieve ∥ llm → verify."""
        executor = DAGExecutor(
            node_runners={
                NodeType.RETRIEVE: mock_retrieve_runner,
                NodeType.LLM: mock_llm_runner,
                NodeType.VERIFY: mock_verify_runner,
            },
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="ret1", type=NodeType.RETRIEVE),
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T2),
                DAGNode(id="ver1", type=NodeType.VERIFY, depends_on=["ret1", "llm1"]),
            ]
        )

        result = await executor.execute(plan)
        assert len(result.node_results) == 3
        assert result.node_results["ver1"].status == NodeStatus.SUCCESS
        # Verify node's output should be the final output
        assert result.final_output is not None

    @pytest.mark.asyncio
    async def test_handles_node_error(self) -> None:
        """Node errors don't crash the executor."""
        executor = DAGExecutor(
            node_runners={
                NodeType.LLM: mock_failing_runner,
            },
            default_timeout=5.0,
            max_retries=1,
        )
        plan = _make_plan(
            [
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T1),
            ]
        )

        result = await executor.execute(plan)
        assert result.node_results["llm1"].status == NodeStatus.ERROR
        assert result.node_results["llm1"].error is not None

    @pytest.mark.asyncio
    async def test_handles_missing_runner(self) -> None:
        """Missing runner produces an error result, not a crash."""
        executor = DAGExecutor(
            node_runners={},  # No runners registered
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T1),
            ]
        )

        result = await executor.execute(plan)
        assert result.node_results["llm1"].status == NodeStatus.ERROR
        assert "No runner" in (result.node_results["llm1"].error or "")

    @pytest.mark.asyncio
    async def test_collects_sse_events(self) -> None:
        """SSE events are emitted and collected."""
        events: list[dict[str, str]] = []

        def collect_event(event: object) -> None:
            events.append({"type": getattr(event, "event_type", "")})

        executor = DAGExecutor(
            node_runners={NodeType.LLM: mock_llm_runner},
            event_callback=collect_event,
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T1),
            ]
        )

        await executor.execute(plan)
        event_types = [e["type"] for e in events]
        assert "node_start" in event_types
        assert "node_complete" in event_types
        assert "done" in event_types

    @pytest.mark.asyncio
    async def test_totals_accumulate(self) -> None:
        """Totals (cost, tokens) accumulate across nodes."""
        executor = DAGExecutor(
            node_runners={
                NodeType.LLM: mock_llm_runner,
                NodeType.VERIFY: mock_verify_runner,
            },
            default_timeout=5.0,
        )
        plan = _make_plan(
            [
                DAGNode(id="llm1", type=NodeType.LLM, tier=Tier.T2),
                DAGNode(id="ver1", type=NodeType.VERIFY, depends_on=["llm1"]),
            ]
        )

        result = await executor.execute(plan)
        assert result.totals.nodes_executed == 2
        assert result.totals.shadow_cost == pytest.approx(0.003, abs=0.0001)
        assert result.totals.tokens_in == 300
        assert result.totals.tokens_out == 80
