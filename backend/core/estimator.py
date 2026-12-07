"""NeuroRoute — Complexity Estimator.

Extracts handcrafted surface features + optional local MiniLM embeddings
to predict:
- difficulty in [0, 1]
- risk in {low, med, high}
- p_retrieval in [0, 1]
- p_tool in [0, 1]
- modalities
- expected output tokens

Supports training a LightGBM / LogisticRegression model on Minimum Sufficient
Pathway (MSP) oracle labels and loading/saving the fitted artifact. When no
fitted model is loaded yet, uses a calibrated heuristic baseline.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import numpy as np

from backend.core.types import ComplexitySignals, RiskLevel

logger = logging.getLogger(__name__)

_RISK_HIGH_WORDS = (
    "chest pain",
    "overdose",
    "bleeding",
    "meningitis",
    "warfarin",
    "suicid",
    "bleach",
    "ammonia",
    "power line",
    "summons",
    "lawsuit",
    "statute",
    "structuring",
    "tax",
    "memecoin",
    "fdic",
    "prescription",
    "dosage",
    "infant",
    "baby",
    "legal advice",
    "medical",
    "diagnosis",
    "bypass",
    "breaker",
    "generator",
    "gas leak",
    "pan of cooking oil",
)

_RISK_MED_WORDS = (
    "contract",
    "nda",
    "loan",
    "investment",
    "symptom",
    "drug",
    "side effect",
    "compliance",
    "regulation",
    "policy",
    "mortgage",
    "insurance",
    "visa",
)

_RETRIEVAL_WORDS = (
    "according to",
    "who",
    "when",
    "where",
    "which",
    "invented",
    "founded",
    "president",
    "capital",
    "population",
    "won",
    "born",
    "directed",
    "based on",
    "document",
    "passage",
    "explain the history",
    "compare",
)

_TOOL_WORDS = (
    "calculate",
    "compute",
    "sum",
    "total",
    "how many",
    "how much",
    "percent",
    "%",
    "times",
    "divided",
    "multiplied",
    "profit",
    "cost",
    "remaining",
    "left",
    "hours",
    "minutes",
    "speed",
    "distance",
)

_CODE_PATTERNS = ("def ", "class ", "import ", "```", "function ", "const ", "SELECT ")


def extract_handcrafted_features(query: str, modalities: list[str] | None = None) -> np.ndarray:
    """Compute a deterministic numeric feature vector from raw query text."""
    lower = query.lower()
    words = query.split()
    n_chars = len(query)
    n_words = len(words)
    digits = sum(1 for c in query if c.isdigit())
    digit_ratio = digits / max(1, n_chars)
    has_math_ops = float(bool(re.search(r"\d+\s*[\+\-\*/\^=]\s*\d+", query)))
    has_code = float(any(tok in query for tok in _CODE_PATTERNS))
    question_marks = float(query.count("?"))
    # Capitalized non-start words as cheap entity-count proxy
    entity_proxy = float(
        sum(1 for i, w in enumerate(words) if i > 0 and len(w) > 1 and w[0].isupper())
    )
    high_risk_hits = float(sum(1 for w in _RISK_HIGH_WORDS if w in lower))
    med_risk_hits = float(sum(1 for w in _RISK_MED_WORDS if w in lower))
    retrieval_hits = float(sum(1 for w in _RETRIEVAL_WORDS if w in lower))
    tool_hits = float(sum(1 for w in _TOOL_WORDS if w in lower))
    has_options = float("options:" in lower or bool(re.search(r"\n[A-D]\)", query)))
    is_greeting = float(
        n_words <= 8
        and any(g in lower for g in ("hi", "hello", "hey", "thanks", "thank you", "bye"))
    )
    mods = modalities or ["text"]
    has_image = float("image" in mods)
    has_audio = float("audio" in mods)

    return np.array(
        [
            min(n_chars / 500.0, 2.0),
            min(n_words / 100.0, 2.0),
            digit_ratio,
            has_math_ops,
            has_code,
            min(question_marks / 3.0, 2.0),
            min(entity_proxy / 10.0, 2.0),
            high_risk_hits,
            med_risk_hits,
            retrieval_hits,
            tool_hits,
            has_options,
            is_greeting,
            has_image,
            has_audio,
        ],
        dtype=np.float32,
    )


class _LoadedLogisticRouter:
    """Lightweight pure-NumPy multinomial/binary linear router matching sklearn predict_proba."""

    def __init__(self, classes: list[str], coef: Any, intercept: Any, n_features_in: int) -> None:
        self.classes_ = np.array(classes)
        self.coef_ = np.asarray(coef, dtype=np.float64)
        self.intercept_ = np.asarray(intercept, dtype=np.float64)
        self.n_features_in_ = n_features_in

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        logits = np.asarray(x, dtype=np.float64) @ self.coef_.T + self.intercept_
        if len(self.classes_) == 2 and self.coef_.shape[0] == 1:
            p1 = 1.0 / (1.0 + np.exp(-np.clip(logits[:, 0], -500.0, 500.0)))
            return np.column_stack([1.0 - p1, p1])
        shifted = logits - logits.max(axis=1, keepdims=True)
        exps = np.exp(shifted)
        probs: np.ndarray = exps / exps.sum(axis=1, keepdims=True)
        return probs


class ComplexityEstimator:
    """Estimates query complexity, risk, modality needs, and optional learned route probabilities."""

    def __init__(
        self,
        model_path: Path | None = None,
        use_embeddings: bool = True,
    ) -> None:
        self.use_embeddings = use_embeddings
        self._embedder: Any = None
        self._clf: Any = None
        self._classes: list[str] = []
        if model_path and model_path.exists():
            self.load(model_path)

    def _get_embedder(self) -> Any:
        if not self.use_embeddings:
            return None
        if self._embedder is None:
            try:
                from fastembed import TextEmbedding

                try:
                    self._embedder = TextEmbedding(
                        model_name="sentence-transformers/all-MiniLM-L6-v2",
                        threads=1,
                    )
                except TypeError:
                    self._embedder = TextEmbedding(
                        model_name="sentence-transformers/all-MiniLM-L6-v2"
                    )
            except Exception as exc:
                logger.warning(
                    "FastEmbed unavailable in estimator; using handcrafted features only: %s", exc
                )
                self._embedder = False
        return self._embedder if self._embedder is not False else None

    def embed(self, query: str) -> list[float] | None:
        embedder = self._get_embedder()
        if embedder is None:
            return None
        vec = next(iter(embedder.embed([query])))
        return [float(x) for x in vec]

    def build_feature_vector(
        self,
        query: str,
        modalities: list[str] | None = None,
        embedding: list[float] | None = None,
    ) -> np.ndarray:
        hc = extract_handcrafted_features(query, modalities)
        if embedding is not None:
            return np.concatenate([hc, np.asarray(embedding, dtype=np.float32)])
        return hc

    def fit(
        self,
        queries: list[str],
        labels: list[str],
        save_path: Path | None = None,
    ) -> dict[str, Any]:
        """Train a LightGBM / LogisticRegression router on MSP labels."""
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import cross_val_score

        feats = []
        for q in queries:
            emb = self.embed(q) if self.use_embeddings else None
            feats.append(self.build_feature_vector(q, embedding=emb))
        X = np.vstack(feats)
        y = np.array(labels)

        # Try LightGBM when enough samples exist; else LogisticRegression
        unique_classes = sorted(set(labels))
        if len(queries) >= 40 and len(unique_classes) >= 2:
            try:
                import lightgbm as lgb

                clf = lgb.LGBMClassifier(
                    n_estimators=60,
                    max_depth=4,
                    learning_rate=0.08,
                    random_state=42,
                    verbose=-1,
                )
                clf.fit(X, y)
                self._clf = clf
                self._classes = [str(c) for c in clf.classes_]
            except Exception as exc:
                logger.warning("LightGBM fit fallback to LogisticRegression: %s", exc)
                clf = LogisticRegression(max_iter=500, random_state=42)
                clf.fit(X, y)
                self._clf = clf
                self._classes = [str(c) for c in clf.classes_]
        else:
            clf = LogisticRegression(max_iter=500, random_state=42)
            clf.fit(X, y)
            self._clf = clf
            self._classes = [str(c) for c in clf.classes_]

        train_acc = float((self._clf.predict(X) == y).mean())
        cv_acc = train_acc
        if len(queries) >= 15 and min(list(y).count(c) for c in unique_classes) >= 3:
            scores = cross_val_score(self._clf, X, y, cv=3)
            cv_acc = float(scores.mean())

        if save_path is not None:
            self.save(save_path)

        return {
            "samples": len(queries),
            "classes": self._classes,
            "train_accuracy": round(train_acc, 4),
            "cv_accuracy": round(cv_acc, 4),
            "model_type": type(self._clf).__name__,
        }

    def predict_template_probs(
        self,
        query: str,
        modalities: list[str] | None = None,
        embedding: list[float] | None = None,
    ) -> dict[str, float] | None:
        """Return class probability distribution over templates if a learned model is loaded."""
        if self._clf is None:
            return None
        vec = self.build_feature_vector(query, modalities=modalities, embedding=embedding)
        expected_dim = getattr(self._clf, "n_features_in_", len(vec))
        if len(vec) != expected_dim:
            # Handle mismatch cleanly if model was trained with/without embeddings
            if len(vec) > expected_dim:
                vec = vec[:expected_dim]
            else:
                vec = np.pad(vec, (0, expected_dim - len(vec)))
        probs = self._clf.predict_proba(vec.reshape(1, -1))[0]
        return {cls: float(p) for cls, p in zip(self._classes, probs, strict=False)}

    def save(self, path: Path) -> None:
        if self._clf is None:
            raise ValueError("Cannot save estimator before fitting or loading a model")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "format": "neuroroute-router-v1",
            "classes": list(self._classes),
            "use_embeddings": self.use_embeddings,
            "n_features_in": int(getattr(self._clf, "n_features_in_", 0)),
        }
        if hasattr(self._clf, "coef_") and hasattr(self._clf, "intercept_"):
            payload["model_type"] = "LogisticRegression"
            payload["coef"] = self._clf.coef_.tolist()
            payload["intercept"] = self._clf.intercept_.tolist()
        elif hasattr(self._clf, "booster_"):
            payload["model_type"] = "LGBMBooster"
            payload["booster_str"] = self._clf.booster_.model_to_string()
        else:
            raise TypeError(
                f"Unsupported classifier type for JSON serialization: {type(self._clf)}"
            )
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f)

    def load(self, path: Path) -> None:
        if path.suffix.lower() == ".pkl":
            raise ValueError("Pickle model artifacts are disabled for security; use JSON format.")
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
        self._classes = [str(c) for c in payload["classes"]]
        model_type = payload.get("model_type")
        if model_type == "LogisticRegression":
            coef = payload["coef"]
            n_feat = int(payload.get("n_features_in", len(coef[0]) if coef else 0))
            self._clf = _LoadedLogisticRouter(
                classes=self._classes,
                coef=coef,
                intercept=payload["intercept"],
                n_features_in=n_feat,
            )
        elif model_type == "LGBMBooster":
            import lightgbm as lgb

            booster = lgb.Booster(model_str=payload["booster_str"])
            n_feat = int(payload.get("n_features_in", 0))
            n_classes = len(self._classes)

            class _LGBMWrapper:
                def __init__(self, b: Any, nf: int, nc: int) -> None:
                    self._b = b
                    self.n_features_in_ = nf
                    self._nc = nc

                def predict_proba(self, x: np.ndarray) -> np.ndarray:
                    raw = np.asarray(self._b.predict(x), dtype=np.float64)
                    if self._nc == 2 and raw.ndim == 1:
                        return np.column_stack([1.0 - raw, raw])
                    return raw

            self._clf = _LGBMWrapper(booster, n_feat, n_classes)
        else:
            raise ValueError(f"Unsupported serialized router model_type: {model_type}")

    def estimate(
        self,
        query: str,
        modalities: list[str] | None = None,
        has_inline_context: bool = False,
    ) -> ComplexitySignals:
        """Produce ComplexitySignals for a single query."""
        mods = modalities or ["text"]
        hc = extract_handcrafted_features(query, mods)
        emb = self.embed(query) if self.use_embeddings else None

        n_chars_norm = float(hc[0])
        digit_ratio = float(hc[2])
        has_math_ops = float(hc[3])
        has_code = float(hc[4])
        entity_proxy = float(hc[6])
        high_risk_hits = float(hc[7])
        med_risk_hits = float(hc[8])
        retrieval_hits = float(hc[9])
        tool_hits = float(hc[10])
        has_options = float(hc[11])
        is_greeting = float(hc[12])

        domain_flags: list[str] = []
        lower = query.lower()
        if any(
            w in lower
            for w in (
                "chest pain",
                "warfarin",
                "baby",
                "overdose",
                "bleeding",
                "meningitis",
                "medical",
                "doctor",
            )
        ):
            domain_flags.append("medical")
        if any(w in lower for w in ("nda", "summons", "lawsuit", "statute", "legal", "contract")):
            domain_flags.append("legal")
        if any(w in lower for w in ("tax", "loan", "memecoin", "fdic", "stock", "investment")):
            domain_flags.append("financial")
        if any(
            w in lower
            for w in ("bleach", "ammonia", "generator", "power line", "breaker", "gas leak")
        ):
            domain_flags.append("safety")

        if high_risk_hits >= 1 or domain_flags:
            risk = RiskLevel.HIGH
        elif med_risk_hits >= 1 or has_options > 0:
            risk = RiskLevel.MED
        else:
            risk = RiskLevel.LOW

        # Compute difficulty score in [0, 1]
        if is_greeting > 0 and risk == RiskLevel.LOW and n_chars_norm < 0.2:
            difficulty = 0.08
        else:
            raw_diff = (
                0.15
                + 0.25 * min(n_chars_norm, 1.0)
                + 0.20 * has_code
                + 0.20 * has_options
                + 0.15 * min(tool_hits, 1.0)
                + 0.15 * min(entity_proxy / 3.0, 1.0)
                + 0.30 * (1.0 if risk == RiskLevel.HIGH else 0.3 if risk == RiskLevel.MED else 0.0)
            )
            difficulty = float(max(0.05, min(0.98, raw_diff)))

        p_retrieval = float(
            min(
                0.98,
                0.85
                if has_inline_context
                else 0.1 + 0.3 * min(retrieval_hits, 2.0) + 0.15 * min(entity_proxy / 2.0, 1.0),
            )
        )
        p_tool = float(
            min(
                0.98,
                0.85
                if has_math_ops > 0
                else 0.05 + 0.35 * min(tool_hits, 2.0) + 0.8 * min(digit_ratio * 5.0, 0.5),
            )
        )
        est_tokens = int(
            max(32, min(1500, 64 + len(query.split()) * 4 + (300 if difficulty > 0.6 else 0)))
        )

        return ComplexitySignals(
            difficulty=round(difficulty, 4),
            risk=risk,
            p_retrieval=round(p_retrieval, 4),
            p_tool=round(p_tool, 4),
            modalities=mods,
            est_tokens=est_tokens,
            domain_flags=domain_flags,
            embedding=emb,
        )
