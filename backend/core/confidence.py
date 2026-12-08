"""NeuroRoute — Calibrated Multi-Signal Confidence Engine.

Combines up to 7 runtime signals into a raw confidence score (using unnormalized
signal weights summing to 1.27, dynamically normalized in `score_raw` by dividing
by the sum of active signal weights), optionally calibrates it via Logistic +
Isotonic regression fitted on a held-out val set, and computes Expected
Calibration Error (ECE) + reliability bin statistics.

Signals combined:
1. verifier_support (0.38): support score from cross-family verifier node
2. self_consistency (0.25): agreement across k samples
3. tool_agreement (0.20): agreement between calculator tool and LLM output
4. execution_health (0.15): 1.0 when all executed nodes succeed, 0.3 after errors
5. retrieval_grounding (0.14): entailment / retrieval similarity score
6. logprob_conf (0.12): exp(mean_logprob) mapped to (0, 1]
7. router_certainty (0.03): 1 - normalized router entropy
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from backend.core.types import ConfidenceReport, NodeResult, NodeStatus


def _extract_signals(
    node_results: dict[str, NodeResult],
    router_entropy: float = 0.0,
) -> dict[str, float]:
    """Extract normalized [0, 1] confidence components from executed nodes."""
    components: dict[str, float] = {
        "router_certainty": max(0.0, min(1.0, 1.0 - router_entropy)),
    }
    had_error = False

    for nr in node_results.values():
        if nr.status == NodeStatus.SKIPPED:
            continue
        if nr.status != NodeStatus.SUCCESS:
            had_error = True
            continue
        if nr.signals.support is not None:
            components["verifier_support"] = max(0.0, min(1.0, nr.signals.support))
        if nr.signals.agreement is not None:
            components["self_consistency"] = max(0.0, min(1.0, nr.signals.agreement))
        if nr.signals.entailment is not None:
            components["retrieval_grounding"] = max(0.0, min(1.0, nr.signals.entailment))
        if nr.signals.tool_match is not None:
            components["tool_agreement"] = max(0.0, min(1.0, nr.signals.tool_match))
        if nr.signals.logprob_mean is not None:
            # logprob_mean <= 0; exp(logprob) in (0, 1]
            lp = max(-5.0, min(0.0, nr.signals.logprob_mean))
            components["logprob_conf"] = float(math.exp(lp))

    if had_error:
        components["execution_health"] = 0.3
    else:
        components["execution_health"] = 1.0

    return components


_SIGNAL_WEIGHTS = {
    "verifier_support": 0.38,
    "self_consistency": 0.25,
    "tool_agreement": 0.20,
    "retrieval_grounding": 0.14,
    "logprob_conf": 0.12,
    "router_certainty": 0.03,
    "execution_health": 0.15,
}


class _LoadedLogistic:
    """Lightweight pure-NumPy Platt logistic inference matching sklearn.LogisticRegression."""

    def __init__(self, classes: list[int], coef: Any, intercept: Any) -> None:
        self.classes_ = np.asarray(classes, dtype=np.int32)
        self.coef_ = np.asarray(coef, dtype=np.float64)
        self.intercept_ = np.asarray(intercept, dtype=np.float64)
        self.n_features_in_ = 1

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        z = np.asarray(x, dtype=np.float64) @ self.coef_.T + self.intercept_
        p1 = 1.0 / (1.0 + np.exp(-np.clip(z[:, 0], -500.0, 500.0)))
        if self.classes_.size == 2 and int(self.classes_[0]) == 1:
            return np.column_stack([p1, 1.0 - p1])
        return np.column_stack([1.0 - p1, p1])


class _LoadedIsotonic:
    """Lightweight pure-NumPy 1D isotonic calibrator matching sklearn.IsotonicRegression."""

    def __init__(
        self,
        x_thresholds: Any,
        y_thresholds: Any,
        y_min: float = 0.01,
        y_max: float = 0.99,
        out_of_bounds: str = "clip",
    ) -> None:
        self.X_thresholds_ = np.asarray(x_thresholds, dtype=np.float64)
        self.y_thresholds_ = np.asarray(y_thresholds, dtype=np.float64)
        self.y_min = float(y_min)
        self.y_max = float(y_max)
        self.out_of_bounds = str(out_of_bounds)

    def predict(self, x: np.ndarray) -> np.ndarray:
        vals = np.interp(np.asarray(x, dtype=np.float64), self.X_thresholds_, self.y_thresholds_)
        clipped: np.ndarray = np.asarray(np.clip(vals, self.y_min, self.y_max), dtype=np.float64)
        return clipped


class ConfidenceEngine:
    """Combines node signals and applies post-hoc probability calibration."""

    def __init__(self, calibrator_path: Path | None = None) -> None:
        self._logistic: Any = None
        self._isotonic: Any = None
        self._ece: float | None = None
        if calibrator_path and calibrator_path.exists():
            self.load(calibrator_path)

    @property
    def is_calibrated(self) -> bool:
        return self._logistic is not None

    def score_raw(self, components: dict[str, float]) -> float:
        """Weighted average over available signals."""
        total_w = 0.0
        weighted_sum = 0.0
        for name, val in components.items():
            w = _SIGNAL_WEIGHTS.get(name, 0.1)
            weighted_sum += w * val
            total_w += w
        if total_w == 0:
            return 0.5
        raw = weighted_sum / total_w
        # Unverified single-shot LLM responses lack external corroboration; cap raw below verified ceiling
        has_corroboration = any(
            k in components
            for k in (
                "verifier_support",
                "self_consistency",
                "tool_agreement",
                "retrieval_grounding",
            )
        )
        if not has_corroboration:
            raw = min(raw, 0.84)
        # Penalize strongly if verifier explicitly gave low support
        if "verifier_support" in components and components["verifier_support"] < 0.4:
            raw = min(raw, components["verifier_support"] + 0.1)
        return round(max(0.01, min(0.99, raw)), 4)

    def fit_calibrator(
        self,
        raw_scores: list[float],
        correct_labels: list[int],
        save_path: Path | None = None,
    ) -> dict[str, Any]:
        """Fit Platt scaling (LogisticRegression) followed by IsotonicRegression."""
        from sklearn.isotonic import IsotonicRegression
        from sklearn.linear_model import LogisticRegression

        x = np.asarray(raw_scores, dtype=np.float64).reshape(-1, 1)
        y = np.asarray(correct_labels, dtype=np.int32)

        if len(set(y.tolist())) < 2 or len(raw_scores) < 10:
            return {"fitted": False, "reason": "Insufficient class diversity or sample count"}

        lr = LogisticRegression(random_state=42)
        lr.fit(x, y)
        platt_probs = lr.predict_proba(x)[:, 1]

        iso = IsotonicRegression(out_of_bounds="clip", y_min=0.01, y_max=0.99)
        iso.fit(platt_probs, y)
        cal_probs = iso.predict(platt_probs)

        self._logistic = lr
        self._isotonic = iso
        self._ece = compute_ece(cal_probs.tolist(), y.tolist())

        if save_path is not None:
            self.save(save_path)

        return {
            "fitted": True,
            "samples": len(raw_scores),
            "ece_before": round(compute_ece(raw_scores, y.tolist()), 4),
            "ece_after": round(self._ece, 4),
        }

    def calibrate(self, raw_score: float) -> float:
        """Map raw score through fitted logistic + isotonic calibrator."""
        if self._logistic is None or self._isotonic is None:
            return raw_score
        p_lr = self._logistic.predict_proba(np.array([[raw_score]]))[:, 1]
        p_iso = float(self._isotonic.predict(p_lr)[0])
        return round(max(0.01, min(0.99, p_iso)), 4)

    def evaluate(
        self,
        node_results: dict[str, NodeResult],
        router_entropy: float = 0.0,
    ) -> ConfidenceReport:
        """Compute ConfidenceReport from completed DAG nodes."""
        components = _extract_signals(node_results, router_entropy=router_entropy)
        raw = self.score_raw(components)
        final = self.calibrate(raw) if self.is_calibrated else raw
        return ConfidenceReport(
            final=final,
            raw=raw,
            components={k: round(v, 4) for k, v in components.items()},
            calibrated=self.is_calibrated,
            ece=self._ece,
        )

    def save(self, path: Path) -> None:
        if self._logistic is None or self._isotonic is None:
            raise ValueError("Cannot save calibrator before fitting or loading")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": "neuroroute-calibrator-v1",
            "ece": self._ece,
            "logistic": {
                "classes": self._logistic.classes_.tolist(),
                "coef": self._logistic.coef_.tolist(),
                "intercept": self._logistic.intercept_.tolist(),
            },
            "isotonic": {
                "x_thresholds": self._isotonic.X_thresholds_.tolist(),
                "y_thresholds": self._isotonic.y_thresholds_.tolist(),
                "y_min": self._isotonic.y_min,
                "y_max": self._isotonic.y_max,
                "out_of_bounds": self._isotonic.out_of_bounds,
            },
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f)

    def load(self, path: Path) -> None:
        if path.suffix.lower() == ".pkl":
            raise ValueError(
                "Pickle calibrator artifacts are disabled for security; use JSON format."
            )

        with open(path, encoding="utf-8") as f:
            payload = json.load(f)

        lr_data = payload["logistic"]
        lr = _LoadedLogistic(
            classes=lr_data["classes"],
            coef=lr_data["coef"],
            intercept=lr_data["intercept"],
        )

        iso_data = payload["isotonic"]
        iso = _LoadedIsotonic(
            x_thresholds=iso_data["x_thresholds"],
            y_thresholds=iso_data["y_thresholds"],
            y_min=iso_data.get("y_min", 0.01),
            y_max=iso_data.get("y_max", 0.99),
            out_of_bounds=iso_data.get("out_of_bounds", "clip"),
        )

        self._logistic = lr
        self._isotonic = iso
        self._ece = payload.get("ece")


def compute_ece(probs: list[float], labels: list[int], n_bins: int = 10) -> float:
    """Expected Calibration Error across equal-width probability bins."""
    if not probs:
        return 0.0
    p_arr = np.asarray(probs, dtype=np.float64)
    y_arr = np.asarray(labels, dtype=np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(probs)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (p_arr >= lo) & (p_arr <= hi) if i == n_bins - 1 else (p_arr >= lo) & (p_arr < hi)
        count = int(mask.sum())
        if count > 0:
            avg_conf = float(p_arr[mask].mean())
            avg_acc = float(y_arr[mask].mean())
            ece += (count / n) * abs(avg_acc - avg_conf)
    return round(float(ece), 4)


def compute_reliability_diagram(
    probs: list[float], labels: list[int], n_bins: int = 10
) -> list[dict[str, Any]]:
    """Return bin-by-bin reliability diagram data for Recharts."""
    p_arr = np.asarray(probs, dtype=np.float64)
    y_arr = np.asarray(labels, dtype=np.float64)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    diagram: list[dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (p_arr >= lo) & (p_arr <= hi) if i == n_bins - 1 else (p_arr >= lo) & (p_arr < hi)
        count = int(mask.sum())
        diagram.append(
            {
                "bin": f"{lo:.1f}-{hi:.1f}",
                "bin_mid": round(float((lo + hi) / 2), 2),
                "count": count,
                "avg_confidence": round(float(p_arr[mask].mean()), 4) if count > 0 else None,
                "accuracy": round(float(y_arr[mask].mean()), 4) if count > 0 else None,
            }
        )
    return diagram
