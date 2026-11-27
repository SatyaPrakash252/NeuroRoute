"""NeuroRoute — Async DAG executor.

Executes a PathwayPlan's node graph with:
- Topological ordering with parallel execution of independent nodes
- Per-node timeout, retry with backoff, and error handling
- SSE event emission for live visualisation
- Full metering (latency, tokens, shadow cost per node)
- Graceful degradation on provider failures
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Callable, Coroutine
from typing import Any

from backend.core.types import (
    DAGNode,
    NodeResult,
    NodeStatus,
    NodeType,
    PathwayPlan,
    ReceiptTotals,
    SSENodeEvent,
)

logger = logging.getLogger(__name__)

# Type alias for node execution functions
NodeExecutor = Callable[[DAGNode, dict[str, NodeResult]], Coroutine[Any, Any, NodeResult]]


class DAGExecutionError(Exception):
    """Raised when DAG execution fails irrecoverably."""


class ExecutorResult:
    """Result of executing a full DAG."""

    def __init__(self) -> None:
        self.node_results: dict[str, NodeResult] = {}
        self.events: list[SSENodeEvent] = []
        self.totals = ReceiptTotals()
        self.final_output: str | None = None
        self.primary_model: str | None = None

    def add_result(self, result: NodeResult) -> None:
        """Add a completed node result and update totals."""
        self.node_results[result.id] = result
        if result.status == NodeStatus.SUCCESS:
            self.totals.shadow_cost += result.shadow_cost
            self.totals.latency_ms += result.latency_ms  # Wall-clock tracked separately
            self.totals.tokens_in += result.tokens_in
            self.totals.tokens_out += result.tokens_out
            self.totals.nodes_executed += 1


class DAGExecutor:
    """Async DAG executor with parallel branches, timeouts, and streaming events.

    Usage:
        executor = DAGExecutor(node_runners={...}, event_callback=emit_sse)
        result = await executor.execute(plan)
    """

    def __init__(
        self,
        node_runners: dict[NodeType, NodeExecutor],
        event_callback: Callable[[SSENodeEvent], Any] | None = None,
        default_timeout: float = 30.0,
        max_retries: int = 2,
    ) -> None:
        """
        Args:
            node_runners: Map of NodeType → async function that executes that node type.
            event_callback: Optional callback for SSE events (live visualisation).
            default_timeout: Default per-node timeout in seconds.
            max_retries: Max retries per node on retryable failures.
        """
        self._runners = node_runners
        self._event_cb = event_callback
        self._default_timeout = default_timeout
        self._max_retries = max_retries

    async def execute(self, plan: PathwayPlan) -> ExecutorResult:
        """Execute a pathway plan's DAG.

        1. Build dependency graph
        2. Find nodes with no dependencies (ready to run)
        3. Run them in parallel
        4. As nodes complete, check if dependants are now ready
        5. Repeat until all nodes are done or a critical failure occurs
        """
        result = ExecutorResult()
        wall_start = time.monotonic()

        # Build adjacency structures
        nodes_by_id: dict[str, DAGNode] = {n.id: n for n in plan.nodes}
        dependants: dict[str, list[str]] = defaultdict(list)
        in_degree: dict[str, int] = {}

        for node in plan.nodes:
            in_degree[node.id] = len(node.depends_on)
            for dep in node.depends_on:
                dependants[dep].append(node.id)

        # Track completed nodes
        completed: set[str] = set()
        # Nodes ready to execute (in-degree == 0)
        ready: set[str] = {nid for nid, deg in in_degree.items() if deg == 0}

        if not ready:
            logger.error("DAG has no root nodes — possible cycle")
            raise DAGExecutionError("DAG has no root nodes")

        while ready:
            # Check budget constraints
            elapsed_ms = (time.monotonic() - wall_start) * 1000
            if elapsed_ms > plan.budget.max_latency_ms:
                logger.warning(
                    "Budget exceeded: %.0f ms > %.0f ms limit",
                    elapsed_ms,
                    plan.budget.max_latency_ms,
                )
                # Mark remaining nodes as skipped
                for nid in ready:
                    result.add_result(
                        NodeResult(
                            id=nid,
                            type=nodes_by_id[nid].type,
                            status=NodeStatus.SKIPPED,
                            error="Budget timeout exceeded",
                        )
                    )
                break

            # Execute all ready nodes in parallel
            tasks = {
                nid: asyncio.create_task(
                    self._execute_node(nodes_by_id[nid], result.node_results, plan.request_id)
                )
                for nid in ready
            }

            # Wait for all parallel nodes to complete
            done_results = await asyncio.gather(*tasks.values(), return_exceptions=True)

            new_ready: set[str] = set()
            for nid, node_result in zip(tasks.keys(), done_results, strict=False):
                if isinstance(node_result, BaseException):
                    # Unexpected exception
                    nr = NodeResult(
                        id=nid,
                        type=nodes_by_id[nid].type,
                        status=NodeStatus.ERROR,
                        error=str(node_result)[:500],
                    )
                    result.add_result(nr)
                else:
                    result.add_result(node_result)

                completed.add(nid)

                # Check if any dependants are now ready
                for dep_id in dependants.get(nid, []):
                    in_degree[dep_id] -= 1
                    if in_degree[dep_id] <= 0 and dep_id not in completed:
                        new_ready.add(dep_id)

            ready = new_ready

        # Determine final output: last LLM or verify node's output
        result.totals.latency_ms = (time.monotonic() - wall_start) * 1000
        result.final_output = self._extract_final_output(plan, result)
        result.primary_model = self._extract_primary_model(result)

        # Emit done event
        await self._emit(
            SSENodeEvent(
                event_type="done",
                request_id=plan.request_id,
                data={"latency_ms": result.totals.latency_ms},
            )
        )

        return result

    async def _execute_node(
        self,
        node: DAGNode,
        completed_results: dict[str, NodeResult],
        request_id: str,
    ) -> NodeResult:
        """Execute a single node with timeout and retry."""
        # Emit start event
        await self._emit(
            SSENodeEvent(
                event_type="node_start",
                request_id=request_id,
                node_id=node.id,
                node_type=node.type.value,
            )
        )

        runner = self._runners.get(node.type)
        if runner is None:
            nr = NodeResult(
                id=node.id,
                type=node.type,
                status=NodeStatus.ERROR,
                error=f"No runner registered for node type: {node.type.value}",
            )
            await self._emit(
                SSENodeEvent(
                    event_type="node_error",
                    request_id=request_id,
                    node_id=node.id,
                    node_type=node.type.value,
                    data={"error": nr.error},
                )
            )
            return nr

        timeout = node.config.get("timeout", self._default_timeout)
        last_error: str | None = None

        for attempt in range(1, self._max_retries + 1):
            try:
                nr = await asyncio.wait_for(
                    runner(node, completed_results),
                    timeout=timeout,
                )
                if nr.status in (NodeStatus.SUCCESS, NodeStatus.SKIPPED):
                    nr.started_at = time.time()
                    nr.finished_at = time.time()
                    await self._emit(
                        SSENodeEvent(
                            event_type="node_complete",
                            request_id=request_id,
                            node_id=node.id,
                            node_type=node.type.value,
                            data={
                                "latency_ms": nr.latency_ms,
                                "tokens_in": nr.tokens_in,
                                "tokens_out": nr.tokens_out,
                                "shadow_cost": nr.shadow_cost,
                                "status": nr.status.value,
                            },
                        )
                    )
                    return nr
                else:
                    last_error = nr.error
                    # Only retry on certain errors
                    if nr.error and (
                        "rate limit" in nr.error.lower() or "timeout" in nr.error.lower()
                    ):
                        # Exponential backoff
                        await asyncio.sleep(min(2**attempt, 8))
                        continue
                    else:
                        # Non-retryable error
                        break

            except TimeoutError:
                last_error = f"Timeout after {timeout}s (attempt {attempt}/{self._max_retries})"
                if attempt < self._max_retries:
                    await asyncio.sleep(min(2**attempt, 8))
            except Exception as e:
                last_error = f"{type(e).__name__}: {str(e)[:300]}"
                break

        # All retries exhausted
        nr = NodeResult(
            id=node.id,
            type=node.type,
            status=NodeStatus.ERROR
            if "timeout" not in (last_error or "").lower()
            else NodeStatus.TIMEOUT,
            error=last_error,
        )
        await self._emit(
            SSENodeEvent(
                event_type="node_error",
                request_id=request_id,
                node_id=node.id,
                node_type=node.type.value,
                data={"error": last_error},
            )
        )
        return nr

    def _extract_final_output(self, plan: PathwayPlan, result: ExecutorResult) -> str | None:
        """Find the final answer from the execution results.

        Priority: verify > self_consistency > llm (last in plan order)
        """
        # Walk nodes in reverse plan order, prefer verify/SC/llm outputs
        for priority_type in [NodeType.VERIFY, NodeType.SELF_CONSISTENCY, NodeType.LLM]:
            for node in reversed(plan.nodes):
                if node.type == priority_type:
                    nr = result.node_results.get(node.id)
                    if nr and nr.status == NodeStatus.SUCCESS and nr.output:
                        return nr.output

        # Fallback: any successful node with output
        for node in reversed(plan.nodes):
            nr = result.node_results.get(node.id)
            if nr and nr.status == NodeStatus.SUCCESS and nr.output:
                return nr.output

        return None

    def _extract_primary_model(self, result: ExecutorResult) -> str | None:
        """Find the primary model used (first LLM node's model)."""
        for nr in result.node_results.values():
            if nr.type == NodeType.LLM and nr.model_id:
                return nr.model_id
        return None

    async def _emit(self, event: SSENodeEvent) -> None:
        """Emit an SSE event via the callback."""
        if self._event_cb:
            try:
                cb_result = self._event_cb(event)
                if asyncio.iscoroutine(cb_result):
                    await cb_result
            except Exception as e:
                logger.warning("SSE event callback error: %s", e)
