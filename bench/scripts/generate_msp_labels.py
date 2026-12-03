"""NeuroRoute — Minimum Sufficient Pathway (MSP) Oracle Label Generator.

The self-supervised core of NeuroRoute:
Runs every training query across candidate templates (T0..T4), scores each
outcome, and labels each query with the CHEAPEST template that produced a
correct answer. Then fits the ComplexityEstimator router and ConfidenceEngine
calibrator on train/val splits with zero leakage.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bench.scripts.run_benchmark import load_retriever, load_split
from bench.scripts.scoring import score_query

from backend.core.confidence import ConfidenceEngine
from backend.core.config import get_settings
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.pii import get_pii_shield
from backend.core.planner import PathwayPlanner, compute_router_entropy
from backend.core.types import Budget, PolicyDial
from backend.nodes.registry import build_node_runners
from backend.providers.setup import build_key_pool

ARTIFACTS_DIR = PROJECT_ROOT / "bench" / "artifacts"
MSP_LABELS_PATH = ARTIFACTS_DIR / "msp_labels.json"
ROUTER_MODEL_PATH = ARTIFACTS_DIR / "router_model.json"
CALIBRATOR_PATH = ARTIFACTS_DIR / "calibrator.json"


async def generate_msp_and_train(
    max_queries: int | None = None, recalibrate_only: bool = False
) -> dict[str, Any]:
    """Run MSP oracle across train split, fit router, and fit calibrator on val."""
    settings = get_settings()
    key_pool = build_key_pool(settings)
    if not key_pool.get_provider_statuses():
        raise RuntimeError("No provider API keys found in .env for live MSP generation.")

    train_queries = [] if recalibrate_only else load_split("train", max_queries=max_queries)
    val_queries = load_split("val", max_queries=max_queries)
    retriever = load_retriever()
    runners = build_node_runners(key_pool, retriever=retriever)
    executor = DAGExecutor(
        node_runners=runners, default_timeout=float(settings.provider_timeout_seconds)
    )
    estimator = ComplexityEstimator(
        model_path=ROUTER_MODEL_PATH if recalibrate_only and ROUTER_MODEL_PATH.exists() else None,
        use_embeddings=True,
    )
    planner = PathwayPlanner()
    conf_engine = ConfidenceEngine()
    pii = get_pii_shield()

    oracle_records: list[dict[str, Any]] = []
    train_texts: list[str] = []
    train_labels: list[str] = []
    router_metrics: dict[str, Any] = {"skipped": True}

    try:
        if not recalibrate_only:
            for q in train_queries:
                safe_q = pii.redact(q.query).redacted_text
                sig = estimator.estimate(safe_q, has_inline_context=bool(q.context))

                chosen_msp = "T3_large_verify"
                trials: list[dict[str, Any]] = []
                # Evaluate cheapest-to-most-expensive templates until first correct answer
                for tmpl in ["T0_cache_tool", "T1_small", "T2_rag_medium", "T3_large_verify"]:
                    plan = planner.build_plan(
                        request_id=f"msp_{q.id}_{tmpl}",
                        query=safe_q,
                        signals=sig,
                        template_id=tmpl,
                        budget=Budget(
                            max_shadow_cost=0.5, max_latency_ms=25000.0, max_escalations=0
                        ),
                        policy=PolicyDial(quality_bias=0.5),
                        inline_context=q.context,
                    )
                    exec_res = await executor.execute(plan)
                    ok, sc = score_query(q, exec_res.final_output)
                    trials.append(
                        {
                            "template": tmpl,
                            "correct": ok,
                            "score": sc,
                            "cost": exec_res.totals.shadow_cost,
                            "latency_ms": exec_res.totals.latency_ms,
                        }
                    )
                    if ok:
                        chosen_msp = tmpl
                        break

                oracle_records.append(
                    {
                        "query_id": q.id,
                        "dataset": q.dataset,
                        "msp_label": chosen_msp,
                        "trials": trials,
                    }
                )
                train_texts.append(safe_q)
                train_labels.append(chosen_msp)

            ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
            with open(MSP_LABELS_PATH, "w", encoding="utf-8") as f:
                json.dump(oracle_records, f, indent=2)

            router_metrics = estimator.fit(train_texts, train_labels, save_path=ROUTER_MODEL_PATH)

        # Calibrate confidence on val split
        val_raw_scores: list[float] = []
        val_correct: list[int] = []
        for q in val_queries:
            safe_q = pii.redact(q.query).redacted_text
            sig = estimator.estimate(safe_q, has_inline_context=bool(q.context))
            probs = estimator.predict_template_probs(safe_q, embedding=sig.embedding)
            entropy = compute_router_entropy(probs)
            tmpl = planner.select_template(
                sig, PolicyDial(quality_bias=0.5), Budget(), learned_probs=probs, query=safe_q
            )
            plan = planner.build_plan(
                request_id=f"cal_{q.id}",
                query=safe_q,
                signals=sig,
                template_id=tmpl,
                inline_context=q.context,
            )
            exec_res = await executor.execute(plan)
            conf = conf_engine.evaluate(exec_res.node_results, router_entropy=entropy)
            ok, _ = score_query(q, exec_res.final_output)
            val_raw_scores.append(conf.raw)
            val_correct.append(1 if ok else 0)

        cal_metrics = conf_engine.fit_calibrator(
            val_raw_scores, val_correct, save_path=CALIBRATOR_PATH
        )
    finally:
        await key_pool.close_all()

    return {"router": router_metrics, "calibrator": cal_metrics, "msp_records": len(oracle_records)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-queries", type=int, default=None)
    parser.add_argument("--recalibrate-only", action="store_true")
    args = parser.parse_args()
    summary = asyncio.run(
        generate_msp_and_train(max_queries=args.max_queries, recalibrate_only=args.recalibrate_only)
    )
    print(json.dumps(summary, indent=2))
