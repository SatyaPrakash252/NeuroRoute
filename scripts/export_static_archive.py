"""Export deterministic static Replay + Benchmark archive for Netlify fallback.

Reads strictly from real stored files in /bench/results/*.json and /bench/datasets/splits/*.jsonl
using backend.api.routes.bench and backend.core.replay. Never fabricates data.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.api.routes.bench import analyze_bench_run, get_bench_run, list_bench_runs  # noqa: E402
from backend.core.bandit import LinUCBBandit  # noqa: E402
from backend.core.estimator import ComplexityEstimator  # noqa: E402
from backend.core.planner import PathwayPlanner  # noqa: E402
from backend.core.replay import ReplayStore  # noqa: E402
from backend.core.types import Budget, PolicyDial  # noqa: E402


async def build_archive() -> dict[str, Any]:
    runs = await list_bench_runs()
    analyses: dict[str, Any] = {}
    run_details: dict[str, Any] = {}
    for r in runs:
        fname = str(r["file"])
        analyses[fname] = await analyze_bench_run(fname)
        full = await get_bench_run(fname)
        run_details[fname] = {
            "run_id": full.get("run_id"),
            "system_id": full.get("system_id"),
            "split": full.get("split"),
            "timestamp": full.get("timestamp"),
            "git_commit": full.get("git_commit"),
            "summary": full.get("summary", {}),
            "sample_results": list(full.get("results", []))[:8],
            "note": f"Preview of first 8 of {len(full.get('results', []))} stored results from /bench/results/{fname}",
        }

    store = ReplayStore()
    raw_records = store._ensure_loaded()
    estimator = ComplexityEstimator(use_embeddings=False)
    planner = PathwayPlanner()
    default_budget = Budget()
    default_policy = PolicyDial(quality_bias=0.5)

    # Keep recorded test runs across B6, B5, B3, B1 so Replay + Arena (B6 vs B3) match authentically
    seen: set[tuple[str, str]] = set()
    exported_records: list[dict[str, Any]] = []
    for rec in raw_records:
        if rec.system_id not in ("B6", "B5", "B3", "B1"):
            continue
        key = (rec.system_id, rec.query_id)
        if key in seen:
            continue
        seen.add(key)
        signals = estimator.estimate(rec.query)
        plan = planner.build_plan(
            request_id="static-preview",
            query=rec.query,
            signals=signals,
            template_id=rec.template_used,
            budget=default_budget,
            policy=default_policy,
        )
        exported_records.append(
            {
                "query_id": rec.query_id,
                "query": rec.query,
                "answer": rec.answer,
                "system_id": rec.system_id,
                "template_used": rec.template_used,
                "shadow_cost": rec.shadow_cost,
                "latency_ms": rec.latency_ms,
                "tokens_total": rec.tokens_total,
                "confidence": rec.confidence,
                "abstained": rec.abstained,
                "source_file": rec.source_file,
                "run_id": rec.run_id,
                "git_commit": rec.git_commit,
                "signals": signals.model_dump(exclude={"embedding"}),
                "nodes": [n.model_dump() for n in plan.nodes],
                "stop_policy": plan.stop_policy.model_dump(),
            }
        )

    bandit = LinUCBBandit()
    return {
        "source": "/bench/results/*.json (commit 6b2c8a5 N=30 matched test & stored runs)",
        "runs": runs,
        "analyses": analyses,
        "run_details": run_details,
        "records": exported_records,
        "bandit": bandit.to_state().model_dump(),
    }


def main() -> None:
    archive = asyncio.run(build_archive())
    out = REPO_ROOT / "frontend" / "public" / "static-archive.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(archive, separators=(",", ":")), encoding="utf-8")
    print(
        f"Wrote {out} ({out.stat().st_size} bytes): "
        f"{len(archive['runs'])} runs, {len(archive['records'])} replay records."
    )


if __name__ == "__main__":
    main()
