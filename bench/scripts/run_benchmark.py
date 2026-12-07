"""NeuroRoute - Benchmark runner for systems B1-B6.

Supports:
- B1: Always-Small (T1)
- B2: Always-Large (T3)
- B3: Fixed Pipeline (Retrieve + T3 + Verify)
- B4: Static Rule Router (handwritten heuristic)
- B5: NeuroRoute (MSP-learned ComplexityEstimator + Planner + Confidence + Controller)
- B6: NeuroRoute + Online LinUCB Bandit

Every run is saved to bench/results/{timestamp}_{git_commit}_{system_id}.json
with real measurements. Never fabricates results.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bench.scripts.scoring import score_query

from backend.core.bandit import LinUCBBandit
from backend.core.cache import SemanticCache
from backend.core.confidence import ConfidenceEngine, compute_ece
from backend.core.config import get_git_commit, get_settings
from backend.core.controller import Controller
from backend.core.estimator import ComplexityEstimator
from backend.core.executor import DAGExecutor
from backend.core.orchestrator import NeuroRouteOrchestrator
from backend.core.pii import get_pii_shield
from backend.core.planner import PathwayPlanner
from backend.core.types import (
    BenchmarkQuery,
    BenchmarkResult,
    BenchmarkRun,
    Budget,
    ComplexitySignals,
    DAGNode,
    NodeType,
    PathwayPlan,
    PolicyDial,
    RiskLevel,
    Tier,
)
from backend.nodes.registry import build_node_runners
from backend.nodes.retrieve import LocalRetriever, Passage
from backend.providers.key_pool import KeyPool
from backend.providers.setup import build_key_pool

SPLITS_DIR = PROJECT_ROOT / "bench" / "datasets" / "splits"
CORPUS_PATH = PROJECT_ROOT / "bench" / "datasets" / "rag_corpus.json"
RESULTS_DIR = PROJECT_ROOT / "bench" / "results"
ARTIFACTS_DIR = PROJECT_ROOT / "bench" / "artifacts"


def load_split(split: str, max_queries: int | None = None) -> list[BenchmarkQuery]:
    path = SPLITS_DIR / f"{split}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"Split not found: {path}. Run download_datasets.py first.")
    items: list[BenchmarkQuery] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(BenchmarkQuery.model_validate_json(line))
    if max_queries is not None and max_queries > 0:
        by_ds: dict[str, list[BenchmarkQuery]] = {}
        for item in items:
            by_ds.setdefault(item.dataset, []).append(item)
        picked: list[BenchmarkQuery] = []
        idx = 0
        while len(picked) < max_queries:
            added = False
            for ds_items in by_ds.values():
                if idx < len(ds_items):
                    picked.append(ds_items[idx])
                    added = True
                    if len(picked) >= max_queries:
                        break
            if not added:
                break
            idx += 1
        return picked
    return items


def load_retriever(embedder_getter: Any = None) -> LocalRetriever:
    import numpy as np

    ret = LocalRetriever(embedder_getter=embedder_getter)
    if CORPUS_PATH.exists():
        with open(CORPUS_PATH, encoding="utf-8") as f:
            raw = json.load(f)
        if raw:
            passages = [Passage(doc_id=r["doc_id"], title=r["title"], text=r["text"]) for r in raw]
            cached_vecs = None
            vec_path = ARTIFACTS_DIR / "rag_vectors.npy"
            if vec_path.exists():
                loaded = np.load(vec_path)
                if loaded.shape[0] == len(passages):
                    cached_vecs = loaded
            ret.add_passages(passages, vectors=cached_vecs)
    return ret


def build_plan_for_system(system_id: str, q: BenchmarkQuery) -> PathwayPlan:
    """Build an execution DAG for baselines B1-B4."""
    redacted_q = get_pii_shield().redact(q.query).redacted_text
    base_signals = ComplexitySignals(
        difficulty=0.5,
        risk=RiskLevel.HIGH if q.dataset == "high_risk" else RiskLevel.LOW,
        p_retrieval=1.0 if q.dataset in ("hotpotqa", "trivia_qa") else 0.0,
        p_tool=1.0 if q.dataset == "gsm8k" else 0.0,
        est_tokens=256,
    )
    ret_cfg: dict[str, Any] = {"query": redacted_q}
    if q.context:
        ret_cfg["inline_context"] = q.context

    if system_id == "B1":
        return PathwayPlan(
            signals=base_signals,
            budget=Budget(max_shadow_cost=0.05, max_latency_ms=15000.0, max_escalations=0),
            nodes=[
                DAGNode(id="llm_t1", type=NodeType.LLM, tier=Tier.T1, config={"query": redacted_q})
            ],
            template_id="B1_always_small",
        )

    if system_id == "B2":
        return PathwayPlan(
            signals=base_signals,
            budget=Budget(max_shadow_cost=0.20, max_latency_ms=25000.0, max_escalations=0),
            nodes=[
                DAGNode(id="llm_t3", type=NodeType.LLM, tier=Tier.T3, config={"query": redacted_q})
            ],
            template_id="B2_always_large",
        )

    if system_id == "B3":
        return PathwayPlan(
            signals=base_signals,
            budget=Budget(max_shadow_cost=0.50, max_latency_ms=30000.0, max_escalations=0),
            nodes=[
                DAGNode(id="ret_1", type=NodeType.RETRIEVE, config=ret_cfg),
                DAGNode(
                    id="llm_t3",
                    type=NodeType.LLM,
                    tier=Tier.T3,
                    config={"query": redacted_q},
                    depends_on=["ret_1"],
                ),
                DAGNode(
                    id="ver_1",
                    type=NodeType.VERIFY,
                    tier=Tier.V,
                    config={"query": redacted_q},
                    depends_on=["ret_1", "llm_t3"],
                ),
            ],
            template_id="B3_fixed_pipeline",
        )

    if system_id == "B4":
        lower = redacted_q.lower()
        risk_words = (
            "chest pain",
            "warfarin",
            "summons",
            "bleach",
            "ammonia",
            "tax",
            "loan",
            "stock",
            "legal",
            "doctor",
            "overdose",
        )
        if any(w in lower for w in risk_words) or q.dataset == "high_risk":
            return PathwayPlan(
                signals=base_signals,
                budget=Budget(max_shadow_cost=0.20, max_latency_ms=25000.0, max_escalations=0),
                nodes=[
                    DAGNode(
                        id="llm_t3", type=NodeType.LLM, tier=Tier.T3, config={"query": redacted_q}
                    ),
                    DAGNode(
                        id="ver_1",
                        type=NodeType.VERIFY,
                        tier=Tier.V,
                        config={"query": redacted_q},
                        depends_on=["llm_t3"],
                    ),
                ],
                template_id="B4_rule_high_risk",
            )
        if len(redacted_q) < 90 and not any(ch.isdigit() for ch in redacted_q):
            return PathwayPlan(
                signals=base_signals,
                budget=Budget(max_shadow_cost=0.05, max_latency_ms=10000.0, max_escalations=0),
                nodes=[
                    DAGNode(
                        id="llm_t1", type=NodeType.LLM, tier=Tier.T1, config={"query": redacted_q}
                    )
                ],
                template_id="B4_rule_easy",
            )
        return PathwayPlan(
            signals=base_signals,
            budget=Budget(max_shadow_cost=0.10, max_latency_ms=15000.0, max_escalations=0),
            nodes=[
                DAGNode(id="ret_1", type=NodeType.RETRIEVE, config=ret_cfg),
                DAGNode(
                    id="llm_t2",
                    type=NodeType.LLM,
                    tier=Tier.T2,
                    config={"query": redacted_q},
                    depends_on=["ret_1"],
                ),
            ],
            template_id="B4_rule_moderate",
        )

    raise ValueError(f"System {system_id} uses orchestrator, not static plan")


def summarize_results(results: list[BenchmarkResult]) -> dict[str, Any]:
    n = len(results)
    if n == 0:
        return {"count": 0}
    correct_count = sum(1 for r in results if r.correct)
    errors = sum(1 for r in results if r.error)
    latencies = sorted(r.latency_ms for r in results)
    total_cost = sum(r.shadow_cost for r in results)
    total_tokens = sum(r.tokens_total for r in results)
    p95_idx = min(n - 1, max(0, int(0.95 * n) - 1))

    conf_pairs = [
        (r.confidence, 1 if r.correct else 0) for r in results if r.confidence is not None
    ]
    ece = (
        compute_ece([c for c, _ in conf_pairs], [lbl for _, lbl in conf_pairs])
        if conf_pairs
        else None
    )

    return {
        "count": n,
        "errors": errors,
        "accuracy": round(correct_count / n, 4),
        "avg_score": round(sum(r.score or 0.0 for r in results) / n, 4),
        "shadow_cost_total": round(total_cost, 6),
        "shadow_cost_per_1k": round((total_cost / n) * 1000, 4),
        "p50_latency_ms": round(statistics.median(latencies), 2),
        "p95_latency_ms": round(latencies[p95_idx], 2),
        "tokens_total": total_tokens,
        "escalation_rate": round(sum(1 for r in results if r.escalations > 0) / n, 4),
        "abstention_rate": round(sum(1 for r in results if r.abstained) / n, 4),
        "ece": ece,
    }


async def run_system(
    system_id: str,
    split: str,
    max_queries: int | None = None,
    concurrency: int = 2,
    quality_bias: float = 0.5,
    retriever: LocalRetriever | None = None,
    estimator: ComplexityEstimator | None = None,
    key_pool: KeyPool | None = None,
) -> BenchmarkRun:
    settings = get_settings()
    owns_key_pool = key_pool is None
    active_key_pool = build_key_pool(settings) if key_pool is None else key_pool
    if not active_key_pool.get_provider_statuses():
        raise RuntimeError(
            "No provider API keys configured in .env. "
            "Copy .env.example to .env and add at least one free API key (Google AI Studio, Groq, or OpenRouter)."
        )

    queries = load_split(split, max_queries=max_queries)
    router_model = ARTIFACTS_DIR / "router_model.json"
    calibrator_file = ARTIFACTS_DIR / "calibrator.json"
    active_estimator = estimator or ComplexityEstimator(
        model_path=router_model if router_model.exists() else None,
        use_embeddings=True,
    )
    active_retriever = retriever or load_retriever(embedder_getter=active_estimator._get_embedder)
    runners = build_node_runners(active_key_pool, retriever=active_retriever)
    executor = DAGExecutor(
        node_runners=runners, default_timeout=float(settings.provider_timeout_seconds)
    )
    planner = PathwayPlanner()
    conf_engine = ConfidenceEngine(
        calibrator_path=calibrator_file if calibrator_file.exists() else None
    )
    controller = Controller(planner)
    cache = SemanticCache(enabled=True)
    bandit = LinUCBBandit()

    sem = asyncio.Semaphore(concurrency)

    async def _eval_one(q: BenchmarkQuery) -> BenchmarkResult:
        async with sem:
            if system_id in ("B1", "B2", "B3", "B4"):
                plan = build_plan_for_system(system_id, q)
                exec_res = await executor.execute(plan)
                ans = exec_res.final_output
                ok, sc = score_query(q, ans, abstained=False)
                conf: float | None = None
                err: str | None = None
                for nr in exec_res.node_results.values():
                    if nr.signals.support is not None:
                        conf = nr.signals.support
                    if nr.error:
                        err = nr.error
                return BenchmarkResult(
                    query_id=q.id,
                    system_id=system_id,
                    answer=ans,
                    correct=ok,
                    score=sc,
                    shadow_cost=exec_res.totals.shadow_cost,
                    latency_ms=round(exec_res.totals.latency_ms, 2),
                    tokens_total=exec_res.totals.tokens_in + exec_res.totals.tokens_out,
                    template_used=plan.template_id,
                    escalations=0,
                    confidence=conf,
                    error=err,
                )

            orch = NeuroRouteOrchestrator(
                executor=executor,
                estimator=active_estimator,
                planner=planner,
                confidence_engine=conf_engine,
                controller=controller,
                cache=cache,
                bandit=bandit,
                use_bandit=(system_id == "B6"),
            )
            receipt = await orch.handle(
                query=q.query,
                request_id=f"{system_id}_{q.id}",
                policy=PolicyDial(quality_bias=quality_bias),
                inline_context=q.context,
            )
            abstained = "abstained" in receipt.flags
            ok, sc = score_query(q, receipt.answer, abstained=abstained)
            err = next((nr.error for nr in receipt.node_results if nr.error), None)
            return BenchmarkResult(
                query_id=q.id,
                system_id=system_id,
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
                error=err,
            )

    try:
        if system_id == "B6":
            results = [await _eval_one(q) for q in queries]
        else:
            results = list(await asyncio.gather(*[_eval_one(q) for q in queries]))
    finally:
        if owns_key_pool:
            await active_key_pool.close_all()

    summary = summarize_results(results)
    return BenchmarkRun(
        system_id=system_id,
        split=split,
        git_commit=get_git_commit(),
        results=results,
        summary=summary,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NeuroRoute benchmarks")
    parser.add_argument("--system", default="B1", help="B1, B2, B3, B4, B5, B6")
    parser.add_argument("--all-systems", action="store_true")
    parser.add_argument("--split", default="val", choices=["train", "val", "test"])
    parser.add_argument("--max-queries", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--quality-bias", type=float, default=0.5)
    parser.add_argument("--output", type=str, default=None)
    parser.add_argument("--output-dir", type=str, default=None)
    args = parser.parse_args()

    systems = ["B1", "B2", "B3", "B4", "B5", "B6"] if args.all_systems else [args.system]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    commit = get_git_commit() or "nogit"

    for sys_id in systems:
        print(f"Running {sys_id} on split={args.split} (max_queries={args.max_queries})...")
        run = asyncio.run(
            run_system(
                sys_id,
                args.split,
                max_queries=args.max_queries,
                concurrency=args.concurrency,
                quality_bias=args.quality_bias,
            )
        )
        if args.output and not args.all_systems:
            out_path = Path(args.output)
        elif args.output_dir:
            out_dir = Path(args.output_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / f"{sys_id}.json"
        else:
            out_path = RESULTS_DIR / f"{ts}_{commit}_{sys_id}_{args.split}.json"

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(run.model_dump_json(indent=2))
        print(f"Saved {out_path} -> {json.dumps(run.summary)}")


if __name__ == "__main__":
    main()
