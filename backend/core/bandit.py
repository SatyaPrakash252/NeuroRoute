"""NeuroRoute — LinUCB Contextual Bandit for Online Self-Optimization.

Learns online over pathway templates (arms T1..T4) given context vectors from
ComplexitySignals + recent system state. Updates ridge regression parameters
(A, b) after every request / feedback so regret & cost decrease over time.
"""

from __future__ import annotations

import time

import numpy as np

from backend.core.types import BanditArm, BanditState, ComplexitySignals, PolicyDial

BANDIT_ARMS = [
    "T1_small",
    "T2_rag_medium",
    "T3_large_verify",
    "T4_multi_verify_abstain",
]


def signals_to_context(
    signals: ComplexitySignals,
    policy: PolicyDial | None = None,
) -> np.ndarray:
    """Convert ComplexitySignals + PolicyDial into a fixed-dim context vector."""
    q_bias = policy.quality_bias if policy else 0.5
    risk_num = 0.0 if signals.risk.value == "low" else 0.5 if signals.risk.value == "med" else 1.0
    return np.array(
        [
            1.0,  # intercept
            signals.difficulty,
            risk_num,
            signals.p_retrieval,
            signals.p_tool,
            min(signals.est_tokens / 1000.0, 1.0),
            q_bias,
        ],
        dtype=np.float64,
    )


class LinUCBBandit:
    """Disjoint LinUCB contextual bandit with persistent state export."""

    def __init__(self, alpha: float = 0.8, context_dim: int = 7) -> None:
        self.alpha = alpha
        self.context_dim = context_dim
        self.total_rounds = 0
        self._A: dict[str, np.ndarray] = {
            arm: np.eye(context_dim, dtype=np.float64) for arm in BANDIT_ARMS
        }
        self._b: dict[str, np.ndarray] = {
            arm: np.zeros(context_dim, dtype=np.float64) for arm in BANDIT_ARMS
        }
        self._pulls: dict[str, int] = {arm: 0 for arm in BANDIT_ARMS}
        self._rewards: dict[str, float] = {arm: 0.0 for arm in BANDIT_ARMS}

    def select_arm(
        self,
        context: np.ndarray,
        allowed_arms: list[str] | None = None,
    ) -> tuple[str, dict[str, float]]:
        """Pick the arm with highest UCB score; return (arm_id, scores_by_arm)."""
        candidates = [a for a in (allowed_arms or BANDIT_ARMS) if a in self._A]
        if not candidates:
            candidates = list(BANDIT_ARMS)

        scores: dict[str, float] = {}
        for arm in candidates:
            A_inv = np.linalg.inv(self._A[arm])
            theta = A_inv @ self._b[arm]
            exploit = float(theta @ context)
            explore = self.alpha * float(np.sqrt(max(0.0, float(context @ A_inv @ context))))
            scores[arm] = round(exploit + explore, 4)

        best_arm = max(scores.items(), key=lambda kv: kv[1])[0]
        return best_arm, scores

    def update(self, arm_id: str, context: np.ndarray, reward: float) -> None:
        """Update LinUCB matrices A_a and b_a from observed reward in [-1, 1] or [0, 1]."""
        if arm_id not in self._A:
            return
        self._A[arm_id] += np.outer(context, context)
        self._b[arm_id] += reward * context
        self._pulls[arm_id] += 1
        self._rewards[arm_id] += reward
        self.total_rounds += 1

    @staticmethod
    def compute_reward(
        quality_proxy: float,
        shadow_cost: float,
        latency_ms: float,
        fixed_cost: float = 0.02,
        fixed_latency_ms: float = 2500.0,
    ) -> float:
        """Composite reward balancing quality preservation with cost/latency savings."""
        cost_saving = max(0.0, min(1.0, 1.0 - (shadow_cost / max(fixed_cost, 1e-6))))
        lat_saving = max(0.0, min(1.0, 1.0 - (latency_ms / max(fixed_latency_ms, 1.0))))
        # Quality dominates: if quality_proxy is low, reward drops sharply
        reward = 0.60 * quality_proxy + 0.25 * cost_saving + 0.15 * lat_saving
        return round(max(0.0, min(1.0, reward)), 4)

    def to_state(self) -> BanditState:
        arms: dict[str, BanditArm] = {}
        for arm in BANDIT_ARMS:
            A_inv = np.linalg.inv(self._A[arm])
            theta = A_inv @ self._b[arm]
            pulls = self._pulls[arm]
            tot_r = self._rewards[arm]
            arms[arm] = BanditArm(
                arm_id=arm,
                pulls=pulls,
                total_reward=round(tot_r, 4),
                avg_reward=round(tot_r / pulls, 4) if pulls > 0 else 0.0,
                theta=[round(float(x), 6) for x in theta],
                A_inv_diag=[round(float(x), 6) for x in np.diag(A_inv)],
            )
        return BanditState(
            algorithm="LinUCB",
            alpha=self.alpha,
            context_dim=self.context_dim,
            arms=arms,
            total_rounds=self.total_rounds,
            updated_at=time.time(),
        )

    def load_state(self, state: BanditState) -> None:
        self.alpha = state.alpha
        self.total_rounds = state.total_rounds
        for arm_id, arm in state.arms.items():
            if arm_id in self._pulls:
                self._pulls[arm_id] = arm.pulls
                self._rewards[arm_id] = arm.total_reward
                if len(arm.A_inv_diag) == self.context_dim and len(arm.theta) == self.context_dim:
                    # Reconstruct approximate A & b from diagonal + theta
                    diag = np.maximum(np.asarray(arm.A_inv_diag, dtype=np.float64), 1e-4)
                    A = np.diag(1.0 / diag)
                    self._A[arm_id] = A
                    self._b[arm_id] = A @ np.asarray(arm.theta, dtype=np.float64)
