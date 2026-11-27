"""NeuroRoute — Pathway Planner.

Maps ComplexitySignals + Budget + PolicyDial (+ optional learned template
probabilities and contextual bandit scores) into a typed DAG (PathwayPlan).

Templates:
- T0_cache_tool: Tool-only (calculator / no LLM)
- T1_small:      Single small fast LLM (T1)
- T2_rag_medium: Parallel retrieve ∥ tool (optional) -> medium LLM (T2)
- T3_large_verify: Large LLM (T3) -> cross-family Verifier (V)
- T4_multi_verify_abstain: Retrieve ∥ Self-Consistency(k=3, T2/T3) -> Verifier (V), abstain-capable
"""

from __future__ import annotations

import math
from typing import Any

from backend.core.types import (
    Budget,
    ComplexitySignals,
    DAGNode,
    NodeType,
    PathwayPlan,
    PolicyDial,
    RiskLevel,
    StopPolicy,
    Tier,
)

TEMPLATE_ORDER = [
    "T0_cache_tool",
    "T1_small",
    "T2_rag_medium",
    "T3_large_verify",
    "T4_multi_verify_abstain",
]

TEMPLATE_EST_COSTS = {
    "T0_cache_tool": 0.0,
    "T1_small": 0.00015,
    "T2_rag_medium": 0.0005,
    "T3_large_verify": 0.006,
    "T4_multi_verify_abstain": 0.015,
}


def compute_router_entropy(probs: dict[str, float] | None) -> float:
    """Normalized Shannon entropy in [0, 1] of router class probabilities."""
    if not probs or len(probs) <= 1:
        return 0.0
    ent = -sum(p * math.log(max(p, 1e-12)) for p in probs.values() if p > 0)
    max_ent = math.log(len(probs))
    return float(max(0.0, min(1.0, ent / max_ent))) if max_ent > 0 else 0.0


class PathwayPlanner:
    """Builds typed DAG PathwayPlans from complexity signals, budget, and policy."""

    version = "v0.2.0"

    def select_template(
        self,
        signals: ComplexitySignals,
        policy: PolicyDial,
        budget: Budget,
        learned_probs: dict[str, float] | None = None,
        bandit_template: str | None = None,
        query: str = "",
    ) -> str:
        """Select initial pathway template respecting risk, budget, policy dial, and learned scores."""
        # High-risk queries always require verification unless budget forbids it
        if signals.risk == RiskLevel.HIGH:
            if policy.quality_bias >= 0.7 or signals.difficulty >= 0.7:
                return "T4_multi_verify_abstain"
            return "T3_large_verify"

        # Pure arithmetic expression can run on T0 tool-only when quality_bias isn't forcing LLM
        if (
            signals.p_tool >= 0.8
            and len(query) < 60
            and any(op in query for op in "+-*/^")
            and not any(
                w in query.lower()
                for w in ("alice", "bob", "john", "dollar", "apple", "if ", "how many")
            )
        ):
            return "T0_cache_tool"

        # Bandit recommendation overrides heuristic/classifier when provided
        if bandit_template in TEMPLATE_ORDER:
            chosen = bandit_template
        elif learned_probs:
            # Blend learned probabilities with quality_bias shift and retrieval signal
            best_tmpl = max(learned_probs.items(), key=lambda kv: kv[1])[0]
            chosen = best_tmpl if best_tmpl in TEMPLATE_ORDER else "T2_rag_medium"
            if chosen == "T1_small" and signals.p_retrieval >= 0.55 and policy.quality_bias >= 0.3:
                chosen = "T2_rag_medium"
        else:
            # Calibrated heuristic mapping shifted by policy dial
            # quality_bias = 0.0 raises threshold (cheaper), 1.0 lowers threshold (higher quality)
            shift = (policy.quality_bias - 0.5) * 0.35
            eff_diff = signals.difficulty + shift

            if signals.p_retrieval >= 0.55:
                chosen = "T3_large_verify" if eff_diff >= 0.72 else "T2_rag_medium"
            elif eff_diff < 0.32 and signals.p_tool < 0.5:
                chosen = "T1_small"
            elif eff_diff < 0.68:
                chosen = "T2_rag_medium"
            else:
                chosen = "T3_large_verify"

        # Enforce budget cap: step down if estimated cost exceeds max_shadow_cost
        idx = TEMPLATE_ORDER.index(chosen)
        while idx > 1 and TEMPLATE_EST_COSTS[TEMPLATE_ORDER[idx]] > budget.max_shadow_cost:
            idx -= 1
        return TEMPLATE_ORDER[idx]

    def build_plan(
        self,
        request_id: str,
        query: str,
        signals: ComplexitySignals,
        template_id: str,
        budget: Budget | None = None,
        policy: PolicyDial | None = None,
        inline_context: str | None = None,
        messages: list[dict[str, Any]] | None = None,
    ) -> PathwayPlan:
        """Instantiate concrete DAGNodes for a selected template."""
        eff_budget = budget or Budget()
        eff_policy = policy or PolicyDial()
        nodes: list[DAGNode] = []

        # Optional modality pre-processing nodes
        modality_deps: list[str] = []
        if "image" in signals.modalities:
            nodes.append(DAGNode(id="ocr_1", type=NodeType.OCR, config={"query": query}))
            modality_deps.append("ocr_1")
        if "audio" in signals.modalities:
            nodes.append(DAGNode(id="stt_1", type=NodeType.STT, config={"query": query}))
            modality_deps.append("stt_1")

        base_llm_cfg: dict[str, Any] = {"query": query, "request_id": request_id}
        if messages:
            base_llm_cfg["messages"] = messages

        ret_cfg: dict[str, Any] = {"query": query, "top_k": 3}
        if inline_context:
            ret_cfg["inline_context"] = inline_context

        if template_id == "T0_cache_tool":
            nodes.append(
                DAGNode(
                    id="tool_1",
                    type=NodeType.TOOL,
                    config={"query": query},
                    depends_on=modality_deps,
                )
            )

        elif template_id == "T1_small":
            deps = list(modality_deps)
            if signals.p_tool >= 0.6:
                nodes.append(
                    DAGNode(
                        id="tool_1",
                        type=NodeType.TOOL,
                        config={"query": query},
                        depends_on=modality_deps,
                    )
                )
                deps.append("tool_1")
            nodes.append(
                DAGNode(
                    id="llm_t1",
                    type=NodeType.LLM,
                    tier=Tier.T1,
                    config=base_llm_cfg,
                    depends_on=deps,
                )
            )

        elif template_id == "T2_rag_medium":
            llm_deps = list(modality_deps)
            if signals.p_retrieval >= 0.4 or inline_context:
                nodes.append(DAGNode(id="ret_1", type=NodeType.RETRIEVE, config=ret_cfg))
                llm_deps.append("ret_1")
            if signals.p_tool >= 0.55:
                nodes.append(DAGNode(id="tool_1", type=NodeType.TOOL, config={"query": query}))
                llm_deps.append("tool_1")
            nodes.append(
                DAGNode(
                    id="llm_t2",
                    type=NodeType.LLM,
                    tier=Tier.T2,
                    config=base_llm_cfg,
                    depends_on=llm_deps,
                )
            )

        elif template_id == "T3_large_verify":
            llm_deps = list(modality_deps)
            if signals.p_retrieval >= 0.4 or inline_context:
                nodes.append(DAGNode(id="ret_1", type=NodeType.RETRIEVE, config=ret_cfg))
                llm_deps.append("ret_1")
            if signals.p_tool >= 0.55:
                nodes.append(DAGNode(id="tool_1", type=NodeType.TOOL, config={"query": query}))
                llm_deps.append("tool_1")
            nodes.append(
                DAGNode(
                    id="llm_t3",
                    type=NodeType.LLM,
                    tier=Tier.T3,
                    config=base_llm_cfg,
                    depends_on=llm_deps,
                )
            )
            ver_deps = ["llm_t3"] + (["ret_1"] if "ret_1" in llm_deps else [])
            nodes.append(
                DAGNode(
                    id="ver_1",
                    type=NodeType.VERIFY,
                    tier=Tier.V,
                    config={"query": query},
                    depends_on=ver_deps,
                )
            )

        else:  # T4_multi_verify_abstain
            sc_deps = list(modality_deps)
            if signals.p_retrieval >= 0.3 or inline_context or signals.risk == RiskLevel.HIGH:
                nodes.append(DAGNode(id="ret_1", type=NodeType.RETRIEVE, config=ret_cfg))
                sc_deps.append("ret_1")
            nodes.append(
                DAGNode(
                    id="sc_1",
                    type=NodeType.SELF_CONSISTENCY,
                    tier=Tier.T2,
                    config={"query": query, "k": 3},
                    depends_on=sc_deps,
                )
            )
            ver_deps = ["sc_1"] + (["ret_1"] if "ret_1" in sc_deps else [])
            nodes.append(
                DAGNode(
                    id="ver_1",
                    type=NodeType.VERIFY,
                    tier=Tier.V,
                    config={"query": query},
                    depends_on=ver_deps,
                )
            )

        # Threshold adjusts slightly with policy dial
        q_shift = (eff_policy.quality_bias - 0.5) * 0.1
        stop_policy = StopPolicy(
            confidence_thresholds={
                "low": max(0.45, min(0.85, 0.60 + q_shift)),
                "med": max(0.60, min(0.92, 0.75 + q_shift)),
                "high": max(0.75, min(0.96, 0.88 + q_shift)),
            },
            allow_abstain=(
                signals.risk == RiskLevel.HIGH or template_id == "T4_multi_verify_abstain"
            ),
        )

        return PathwayPlan(
            request_id=request_id,
            signals=signals,
            budget=eff_budget,
            nodes=nodes,
            stop_policy=stop_policy,
            template_id=template_id,
            planner_version=self.version,
        )

    def next_escalation_template(self, current_template: str) -> str | None:
        """Return the next higher template, or None if already at max."""
        if current_template not in TEMPLATE_ORDER:
            return "T3_large_verify"
        idx = TEMPLATE_ORDER.index(current_template)
        if idx + 1 >= len(TEMPLATE_ORDER):
            return None
        return TEMPLATE_ORDER[idx + 1]
