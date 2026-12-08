"""NeuroRoute — End-to-End Inference Orchestrator.

Wires together the full NeuroRoute pipeline:
Ingress -> PII Shield -> Semantic Cache -> Complexity Estimator ->
Pathway Planner (+ optional Bandit) -> DAG Executor -> Confidence Engine ->
Value-of-Computation Controller (stop / escalate / abstain) ->
Counterfactual + RouteReceipt -> Cache store + Bandit update.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from typing import Any, Literal

from backend.core.bandit import LinUCBBandit, signals_to_context
from backend.core.cache import SemanticCache
from backend.core.confidence import ConfidenceEngine
from backend.core.config import get_git_commit
from backend.core.controller import Controller
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.pii import get_pii_shield
from backend.core.planner import TEMPLATE_ORDER, PathwayPlanner, compute_router_entropy
from backend.core.replay import ReplayStore
from backend.core.types import (
    Budget,
    ConfidenceReport,
    Counterfactual,
    Escalation,
    NodeResult,
    NodeStatus,
    PathwayPlan,
    PolicyDial,
    ReceiptTotals,
    RiskLevel,
    RouteReceipt,
    SSENodeEvent,
)

# Indicative B3 Fixed-Pipeline counterfactual baseline (used when per-query B3 wasn't run)
DEFAULT_FIXED_COST = 0.015
DEFAULT_FIXED_LATENCY_MS = 2500.0


class NeuroRouteOrchestrator:
    """Executes the complete self-optimizing inference pipeline."""

    def __init__(
        self,
        executor: DAGExecutor,
        estimator: ComplexityEstimator | None = None,
        planner: PathwayPlanner | None = None,
        confidence_engine: ConfidenceEngine | None = None,
        controller: Controller | None = None,
        cache: SemanticCache | None = None,
        bandit: LinUCBBandit | None = None,
        use_bandit: bool = False,
        replay_store: ReplayStore | None = None,
        fixed_baseline_cost: float = DEFAULT_FIXED_COST,
        fixed_baseline_latency_ms: float = DEFAULT_FIXED_LATENCY_MS,
    ) -> None:
        self.executor = executor
        self.estimator = estimator or ComplexityEstimator(use_embeddings=False)
        self.planner = planner or PathwayPlanner()
        self.confidence_engine = confidence_engine or ConfidenceEngine()
        self.controller = controller or Controller(self.planner)
        self.cache = cache or SemanticCache()
        self.bandit = bandit or LinUCBBandit()
        self.use_bandit = use_bandit
        self.replay_store = replay_store or ReplayStore()
        self.fixed_baseline_cost = fixed_baseline_cost
        self.fixed_baseline_latency_ms = fixed_baseline_latency_ms
        self._pii = get_pii_shield()

    async def handle(
        self,
        query: str,
        request_id: str | None = None,
        budget: Budget | None = None,
        policy: PolicyDial | None = None,
        modalities: list[str] | None = None,
        inline_context: str | None = None,
        messages: list[dict[str, Any]] | None = None,
        event_callback: Callable[[SSENodeEvent], Any] | None = None,
        counterfactual_override: tuple[float, float] | None = None,
        cache_namespace: str = "global",
        force_template: str | None = None,
        replay: bool = False,
    ) -> RouteReceipt:
        """Process a query end-to-end and return a RouteReceipt."""
        req_id = request_id or uuid.uuid4().hex[:16]
        wall_start = time.monotonic()
        eff_budget = budget or Budget()
        eff_policy = policy or PolicyDial()
        flags: list[str] = []

        # 1. PII Shield (before any external API or cache lookup)
        redaction = self._pii.redact(query)
        safe_query = redaction.redacted_text
        pii_count = redaction.count

        safe_inline_context: str | None = inline_context
        if inline_context:
            ctx_red = self._pii.redact(inline_context)
            safe_inline_context = ctx_red.redacted_text
            pii_count += ctx_red.count

        safe_messages: list[dict[str, Any]] | None = None
        if messages:
            safe_messages = []
            for m in messages:
                c = m.get("content", "")
                if isinstance(c, str):
                    m_red = self._pii.redact(c)
                    safe_c: Any = m_red.redacted_text
                    pii_count += m_red.count
                elif isinstance(c, list):
                    safe_parts: list[Any] = []
                    for part in c:
                        if isinstance(part, dict) and part.get("type") == "text":
                            p_red = self._pii.redact(str(part.get("text", "")))
                            pii_count += p_red.count
                            safe_parts.append({**part, "text": p_red.redacted_text})
                        else:
                            safe_parts.append(part)
                    safe_c = safe_parts
                else:
                    safe_c = c
                safe_messages.append({"role": m.get("role", "user"), "content": safe_c})

        if pii_count > 0:
            flags.append(f"pii_redacted:{pii_count}")

        # 2. Complexity Estimation (needed for embedding + cache + routing)
        signals = self.estimator.estimate(
            safe_query,
            modalities=modalities,
            has_inline_context=bool(safe_inline_context),
        )

        # 2.5 Explicit Replay Mode (replays real stored benchmark runs)
        if replay:
            pref_sys = "B3" if force_template == "T3_large_verify" else None
            rec = self.replay_store.find_match(
                safe_query, allow_fallback=False, preferred_system_id=pref_sys
            )
            if rec is not None:
                return self.replay_store.build_receipt(
                    request_id=req_id,
                    query=safe_query,
                    signals=signals,
                    rec=rec,
                    budget=eff_budget,
                    policy=eff_policy,
                    extra_flags=flags,
                    fixed_cost=self.fixed_baseline_cost,
                    fixed_latency_ms=self.fixed_baseline_latency_ms,
                )
            replay_flags = [*flags, "replayed", "no_stored_match"]
            plan = self.planner.build_plan(
                request_id=req_id,
                query=safe_query,
                signals=signals,
                template_id="T0_cache_tool",
                budget=eff_budget,
                policy=eff_policy,
            )
            plan.planner_version = "replay-v1"
            plan.nodes = []
            no_match_msg = (
                f'No stored benchmark run closely matches "{safe_query}". '
                "Turn off Replay Stored to route custom queries via live cloud models, "
                "or select one of the stored benchmark scenarios below."
            )
            return RouteReceipt(
                request_id=req_id,
                query=safe_query,
                answer=no_match_msg,
                plans=[plan],
                node_results=[],
                escalations=[],
                totals=ReceiptTotals(shadow_cost=0.0, latency_ms=0.0),
                confidence=ConfidenceReport(
                    final=0.0,
                    raw=0.0,
                    components={"no_stored_match": 1.0},
                    calibrated=False,
                ),
                counterfactual=self._build_counterfactual(0.0, 0.0, counterfactual_override),
                provenance=["replay:no-stored-match"],
                flags=replay_flags,
                git_commit=get_git_commit(),
            )

        # 3. Semantic Cache Lookup (isolated by caller namespace & skipped for multi-turn/inline context/forced template)
        is_multi_turn = bool(safe_messages and len(safe_messages) > 1)
        cache_hit = (
            None
            if (safe_inline_context or is_multi_turn or force_template)
            else self.cache.lookup(
                safe_query, embedding=signals.embedding, namespace=cache_namespace
            )
        )
        if cache_hit is not None:
            latency_ms = (time.monotonic() - wall_start) * 1000
            flags.append("cached")
            plan = self.planner.build_plan(
                request_id=req_id,
                query=safe_query,
                signals=signals,
                template_id="T0_cache_tool",
                budget=eff_budget,
                policy=eff_policy,
            )
            cf = self._build_counterfactual(0.0, latency_ms, counterfactual_override)
            return RouteReceipt(
                request_id=req_id,
                query=safe_query,
                answer=cache_hit.answer,
                plans=[plan],
                node_results=[],
                escalations=[],
                totals=ReceiptTotals(shadow_cost=0.0, latency_ms=round(latency_ms, 2)),
                confidence=ConfidenceReport(
                    final=0.96,
                    raw=0.96,
                    components={"cache_hit": 1.0},
                    calibrated=False,
                ),
                counterfactual=cf,
                provenance=["semantic_cache"],
                flags=flags,
                git_commit=get_git_commit(),
            )

        # 4. Initial Template Selection (Explicit override, Learned Router, or Bandit)
        learned_probs = self.estimator.predict_template_probs(
            safe_query, modalities=signals.modalities, embedding=signals.embedding
        )
        router_entropy = compute_router_entropy(learned_probs)

        if force_template and force_template in TEMPLATE_ORDER:
            template_id = force_template
        else:
            bandit_arm: str | None = None
            if self.use_bandit and signals.risk != RiskLevel.HIGH and self.bandit.total_rounds >= 4:
                ctx = signals_to_context(signals, eff_policy)
                allowed_arms: list[str] | None = None
                if (
                    signals.risk == RiskLevel.LOW
                    and signals.difficulty < 0.35
                    and signals.p_retrieval < 0.45
                ):
                    allowed_arms = ["T1_small", "T2_rag_medium"]
                bandit_arm, _ = self.bandit.select_arm(ctx, allowed_arms=allowed_arms)

            template_id = self.planner.select_template(
                signals=signals,
                policy=eff_policy,
                budget=eff_budget,
                learned_probs=learned_probs,
                bandit_template=bandit_arm,
                query=safe_query,
            )

        # 5. Execution + Escalation Loop
        plans: list[PathwayPlan] = []
        all_node_results: list[NodeResult] = []
        escalations: list[Escalation] = []
        total_cost = 0.0
        total_tokens_in = 0
        total_tokens_out = 0
        total_nodes = 0
        final_answer: str | None = None
        confidence: ConfidenceReport | None = None

        # Attach per-request SSE callback temporarily if provided
        prev_cb = self.executor._event_cb
        if event_callback is not None:
            self.executor._event_cb = event_callback

        try:
            for step in range(eff_budget.max_escalations + 1):
                plan = self.planner.build_plan(
                    request_id=req_id,
                    query=safe_query,
                    signals=signals,
                    template_id=template_id,
                    budget=eff_budget,
                    policy=eff_policy,
                    inline_context=safe_inline_context,
                    messages=safe_messages,
                )
                plans.append(plan)

                exec_res = await self.executor.execute(plan)
                all_node_results.extend(exec_res.node_results.values())
                total_cost += exec_res.totals.shadow_cost
                total_tokens_in += exec_res.totals.tokens_in
                total_tokens_out += exec_res.totals.tokens_out
                total_nodes += exec_res.totals.nodes_executed

                if exec_res.final_output:
                    final_answer = exec_res.final_output

                had_err = any(
                    nr.status in (NodeStatus.ERROR, NodeStatus.TIMEOUT)
                    for nr in exec_res.node_results.values()
                )
                confidence = self.confidence_engine.evaluate(
                    exec_res.node_results, router_entropy=router_entropy
                )

                elapsed_ms = (time.monotonic() - wall_start) * 1000
                decision = self.controller.decide(
                    plan=plan,
                    confidence=confidence,
                    escalations_so_far=step,
                    spent_cost=total_cost,
                    elapsed_ms=elapsed_ms,
                    had_execution_error=had_err,
                )

                if decision.action == "escalate" and decision.next_template:
                    escalations.append(
                        Escalation(
                            reason=decision.reason,
                            from_template=template_id,
                            to_template=decision.next_template,
                            confidence_before=confidence.final,
                        )
                    )
                    if event_callback:
                        ev = SSENodeEvent(
                            event_type="escalation",
                            request_id=req_id,
                            data={
                                "from": template_id,
                                "to": decision.next_template,
                                "reason": decision.reason,
                            },
                        )
                        cb_r = event_callback(ev)
                        if hasattr(cb_r, "__await__"):
                            await cb_r
                    template_id = decision.next_template
                    continue

                if decision.action == "abstain":
                    flags.append("abstained")
                    final_answer = decision.abstain_message or final_answer
                    break

                # Stop
                break
        finally:
            self.executor._event_cb = prev_cb

        # Fill post-escalation confidence if any escalations occurred
        if escalations and confidence is not None:
            escalations[-1].confidence_after = confidence.final

        total_latency_ms = (time.monotonic() - wall_start) * 1000

        # If all nodes failed and no output was produced, attempt stored-run Replay fallback
        if not final_answer:
            flags.append("provider_unavailable")
            pref_sys = "B3" if force_template == "T3_large_verify" else None
            rec = self.replay_store.find_match(
                safe_query, allow_fallback=False, preferred_system_id=pref_sys
            )
            if rec is not None:
                return self.replay_store.build_receipt(
                    request_id=req_id,
                    query=safe_query,
                    signals=signals,
                    rec=rec,
                    budget=eff_budget,
                    policy=eff_policy,
                    extra_flags=flags,
                    fixed_cost=self.fixed_baseline_cost,
                    fixed_latency_ms=self.fixed_baseline_latency_ms,
                )
            final_answer = (
                "NeuroRoute could not obtain a response from any configured free-tier provider "
                "(rate limits or network unavailable). Please retry or enable Replay mode."
            )

        # 6. Cache & Bandit Online Update (do not cache forced overrides, PII-bearing, or multi-turn prompts)
        if (
            final_answer
            and "abstained" not in flags
            and "provider_unavailable" not in flags
            and pii_count == 0
            and not is_multi_turn
            and not safe_inline_context
            and not force_template
            and confidence is not None
            and confidence.final >= 0.75
        ):
            self.cache.put(
                safe_query,
                final_answer,
                embedding=signals.embedding,
                namespace=cache_namespace,
            )

        if (
            self.use_bandit
            and not force_template
            and confidence is not None
            and "provider_unavailable" not in flags
        ):
            ctx = signals_to_context(signals, eff_policy)
            chosen_arm = plans[0].template_id
            reward = LinUCBBandit.compute_reward(
                quality_proxy=confidence.final,
                shadow_cost=total_cost,
                latency_ms=total_latency_ms,
                fixed_cost=self.fixed_baseline_cost,
                fixed_latency_ms=self.fixed_baseline_latency_ms,
            )
            self.bandit.update(chosen_arm, ctx, reward)

        provenance = sorted(
            {
                f"{nr.provider.value}:{nr.model_id}"
                for nr in all_node_results
                if nr.provider and nr.model_id
            }
        )
        cf = self._build_counterfactual(total_cost, total_latency_ms, counterfactual_override)

        return RouteReceipt(
            request_id=req_id,
            query=safe_query,
            answer=final_answer,
            plans=plans,
            node_results=all_node_results,
            escalations=escalations,
            totals=ReceiptTotals(
                shadow_cost=round(total_cost, 8),
                latency_ms=round(total_latency_ms, 2),
                tokens_in=total_tokens_in,
                tokens_out=total_tokens_out,
                nodes_executed=total_nodes,
            ),
            confidence=confidence,
            counterfactual=cf,
            provenance=provenance,
            flags=flags,
            git_commit=get_git_commit(),
        )

    def _build_counterfactual(
        self,
        actual_cost: float,
        actual_latency_ms: float,
        override: tuple[float, float] | None,
    ) -> Counterfactual:
        source: Literal["measured", "estimated"] = (
            "measured" if override is not None else "estimated"
        )
        if override is not None:
            fixed_cost, fixed_lat = override
        else:
            fixed_cost = self.fixed_baseline_cost
            fixed_lat = self.fixed_baseline_latency_ms

        cost_savings = ((fixed_cost - actual_cost) / fixed_cost * 100.0) if fixed_cost > 0 else 0.0
        lat_savings = (
            ((fixed_lat - actual_latency_ms) / fixed_lat * 100.0) if fixed_lat > 0 else 0.0
        )
        return Counterfactual(
            fixed_cost=round(fixed_cost, 8),
            fixed_latency=round(fixed_lat, 2),
            savings_pct=round(cost_savings, 2),
            latency_savings_pct=round(lat_savings, 2),
            source=source,
        )
