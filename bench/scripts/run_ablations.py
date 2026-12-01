"""NeuroRoute - Ablation study runner.

Measures the individual contribution of each NeuroRoute component by disabling
one mechanism at a time on the validation/test split:
- no_escalation (max_escalations=0)
- no_cache (SemanticCache disabled)
- no_bandit (B5 vs B6)
- no_retrieval_gating (p_retrieval forced to 0)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bench.scripts.run_benchmark import (
    ARTIFACTS_DIR,
    RESULTS_DIR,
    load_retriever,
    load_split,
    summarize_results,
)
from bench.scripts.scoring import score_query

from backend.core.cache import SemanticCache
from backend.core.confidence import ConfidenceEngine
from backend.core.config import get_git_commit, get_settings
from backend.core.controller import Controller
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.planner import PathwayPlanner
from backend.core.types import (
    BenchmarkResult,
    BenchmarkRun,
    Budget,
    DAGNode,
    NodeResult,
    NodeStatus,
    NodeType,
)
from backend.nodes.registry import build_node_runners
from backend.providers.setup import build_key_pool


async def run_ablation(
    ablation_name: str, split: str = "val", max_queries: int | None = None
) -> BenchmarkRun:
    settings = get_settings()
    key_pool = build_key_pool(settings)
    if not key_pool.get_provider_statuses():
        raise RuntimeError("No provider API keys configured in .env")

    queries = load_split(split, max_queries=max_queries)
    retriever = load_retriever()
    runners = build_node_runners(key_pool, retriever=retriever)
    if ablation_name == "no_verifier":

        async def _passthrough_verify(node: DAGNode, deps: dict[str, NodeResult]) -> NodeResult:
            for dep_id in node.depends_on:
                dep = deps.get(dep_id)
                if dep and dep.status == NodeStatus.SUCCESS and dep.output:
                    return NodeResult(
                        id=node.id,
                        type=NodeType.VERIFY,
                        status=NodeStatus.SKIPPED,
                        output=dep.output,
                    )
            return NodeResult(id=node.id, type=NodeType.VERIFY, status=NodeStatus.SKIPPED)

        runners[NodeType.VERIFY] = _passthrough_verify

    executor = DAGExecutor(
        node_runners=runners, default_timeout=float(settings.provider_timeout_seconds)
    )

    router_model = ARTIFACTS_DIR / "router_model.json"
    calibrator_file = ARTIFACTS_DIR / "calibrator.json"
    estimator = ComplexityEstimator(
        model_path=None
        if ablation_name == "no_estimator"
        else (router_model if router_model.exists() else None),
        use_embeddings=(ablation_name != "no_estimator"),
    )
    planner = PathwayPlanner()
    conf_engine = ConfidenceEngine(
        calibrator_path=calibrator_file if calibrator_file.exists() else None
    )
    controller = Controller(planner)
    cache = SemanticCache(enabled=(ablation_name != "no_cache"))

    orch = NeuroRouteOrchestrator(
        executor=executor,
        estimator=estimator,
        planner=planner,
        confidence_engine=conf_engine,
        controller=controller,
        cache=cache,
        use_bandit=False,
    )

    max_esc = 0 if ablation_name == "no_escalation" else 2
    forced = "T2_rag_medium" if ablation_name == "no_estimator" else None
    results: list[BenchmarkResult] = []
    try:
        for q in queries:
            ctx = None if ablation_name == "no_retrieval_gating" else q.context
            receipt = await orch.handle(
                query=q.query,
                budget=Budget(max_escalations=max_esc),
                inline_context=ctx,
                force_template=forced,
            )
            abstained = "abstained" in receipt.flags
            ok, sc = score_query(q, receipt.answer, abstained=abstained)
            results.append(
                BenchmarkResult(
                    query_id=q.id,
                    system_id=f"ablation_{ablation_name}",
                    answer=receipt.answer,
                    correct=ok,
                    score=sc,
                    shadow_cost=receipt.totals.shadow_cost,
                    latency_ms=round(receipt.totals.latency_ms, 2),
                    tokens_total=receipt.totals.tokens_in + receipt.totals.tokens_out,
                    template_used=receipt.plans[-1].template_id if receipt.plans else None,
                    escalations=len(receipt.escalations),
                    confidence=receipt.confidence.final if receipt.confidence else None,
                    abstained=abstained,
                )
            )
    finally:
        await key_pool.close_all()

    return BenchmarkRun(
        system_id=f"ablation_{ablation_name}",
        split=split,
        git_commit=get_git_commit(),
        results=results,
        summary=summarize_results(results),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="val")
    parser.add_argument("--max-queries", type=int, default=20)
    parser.add_argument("--output-dir", type=str, default=str(RESULTS_DIR))
    parser.add_argument(
        "--ablations",
        nargs="+",
        default=["no_escalation", "no_cache", "no_retrieval_gating", "no_estimator", "no_verifier"],
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in args.ablations:
        run = asyncio.run(run_ablation(name, split=args.split, max_queries=args.max_queries))
        out_path = out_dir / f"ablation_{name}_{time.strftime('%Y%m%d_%H%M%S')}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(run.model_dump_json(indent=2))
        print(f"Ablation {name}: {json.dumps(run.summary)}")


if __name__ == "__main__":
    main()
