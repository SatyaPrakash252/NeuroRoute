"""NeuroRoute — Value-of-Computation Controller.

Decides after a DAG execution whether to:
- STOP: return the answer (confidence >= threshold or VoC too low for non-high-risk)
- ESCALATE: upgrade to a stronger pathway template when expected confidence gain
  per dollar/ms exceeds threshold AND budget/escalation caps allow
- ABSTAIN: refuse to bluff when risk is HIGH and confidence remains below threshold
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from backend.core.planner import TEMPLATE_EST_COSTS, PathwayPlanner
from backend.core.types import ConfidenceReport, PathwayPlan, RiskLevel

DecisionAction = Literal["stop", "escalate", "abstain"]

# Empirical expected confidence gain when escalating from template i -> i+1
_EXPECTED_GAIN = {
    "T0_cache_tool": 0.25,
    "T1_small": 0.20,
    "T2_rag_medium": 0.16,
    "T3_large_verify": 0.10,
}


@dataclass
class ControllerDecision:
    action: DecisionAction
    reason: str
    next_template: str | None = None
    abstain_message: str | None = None


class Controller:
    """Value-of-Computation decision controller."""

    def __init__(self, planner: PathwayPlanner | None = None) -> None:
        self.planner = planner or PathwayPlanner()

    def decide(
        self,
        plan: PathwayPlan,
        confidence: ConfidenceReport,
        escalations_so_far: int,
        spent_cost: float,
        elapsed_ms: float,
        had_execution_error: bool = False,
    ) -> ControllerDecision:
        """Choose stop, escalate, or abstain based on calibrated confidence and VoC."""
        risk_key = plan.signals.risk.value
        conf_threshold = plan.stop_policy.confidence_thresholds.get(risk_key, 0.75)

        # 1. Sufficient confidence & no execution failure -> STOP
        if confidence.final >= conf_threshold and not had_execution_error:
            return ControllerDecision(
                action="stop",
                reason=f"Confidence {confidence.final:.2f} >= threshold {conf_threshold:.2f} ({risk_key} risk)",
            )

        # 2. Check if escalation is allowed by budget & template ladder
        next_tmpl = self.planner.next_escalation_template(plan.template_id)
        can_escalate = (
            next_tmpl is not None
            and escalations_so_far < plan.budget.max_escalations
            and elapsed_ms < plan.budget.max_latency_ms
        )

        if can_escalate and next_tmpl is not None:
            marginal_cost = max(
                1e-5,
                TEMPLATE_EST_COSTS.get(next_tmpl, 0.01)
                - TEMPLATE_EST_COSTS.get(plan.template_id, 0.0),
            )
            if (
                spent_cost + marginal_cost <= plan.budget.max_shadow_cost
                or plan.signals.risk == RiskLevel.HIGH
            ):
                expected_gain = _EXPECTED_GAIN.get(plan.template_id, 0.10)
                # Normalize VoC ratio (gain per $0.01 spent)
                voc_ratio = expected_gain / (marginal_cost * 100.0)
                if (
                    had_execution_error
                    or voc_ratio >= plan.stop_policy.value_ratio_threshold
                    or plan.signals.risk == RiskLevel.HIGH
                ):
                    return ControllerDecision(
                        action="escalate",
                        reason=(
                            f"Confidence {confidence.final:.2f} < {conf_threshold:.2f}; "
                            f"VoC ratio={voc_ratio:.2f} justifies escalating {plan.template_id} -> {next_tmpl}"
                        ),
                        next_template=next_tmpl,
                    )

        # 3. Cannot escalate further (or VoC too low). Should we abstain?
        if (
            plan.stop_policy.allow_abstain
            and plan.signals.risk == RiskLevel.HIGH
            and confidence.final < conf_threshold
        ):
            low_signals = [k for k, v in confidence.components.items() if v < 0.6]
            detail = (
                f"Weak signals: {', '.join(low_signals)}"
                if low_signals
                else "Insufficient verification support"
            )
            return ControllerDecision(
                action="abstain",
                reason=f"High-risk query with confidence {confidence.final:.2f} < {conf_threshold:.2f}; abstaining to avoid hallucination",
                abstain_message=(
                    f"⚠️ **Low Confidence Abstention** (confidence: {confidence.final:.0%}, threshold: {conf_threshold:.0%})\n\n"
                    f"This is a high-risk ({', '.join(plan.signals.domain_flags) or 'sensitive'}) query, and NeuroRoute could not "
                    f"verify a safe, high-confidence answer within budget. {detail}. Please consult a qualified professional."
                ),
            )

        # 4. Otherwise stop and return best available answer
        return ControllerDecision(
            action="stop",
            reason=f"Stopping at {plan.template_id} (conf={confidence.final:.2f}, budget/VoC limit reached)",
        )
