"""NeuroRoute — Benchmark runs listing & live sample trigger endpoints."""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.api.deps import get_app_state
from backend.core.confidence import compute_ece, compute_reliability_diagram
from backend.core.config import DATASETS_DIR, RESULTS_DIR, get_git_commit
from backend.core.types import BenchmarkRun

router = APIRouter()


class LiveBenchRequest(BaseModel):
    system_id: str = Field(default="B1")
    split: str = Field(default="val")
    max_queries: int = Field(default=5, ge=1, le=20)


@router.get("/api/bench/runs")
async def list_bench_runs() -> list[dict[str, Any]]:
    """Load real stored benchmark runs from /bench/results/*.json."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    runs: list[dict[str, Any]] = []
    for path in sorted(RESULTS_DIR.glob("*.json"), reverse=True):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            runs.append(
                {
                    "file": path.name,
                    "run_id": data.get("run_id"),
                    "system_id": data.get("system_id"),
                    "split": data.get("split"),
                    "timestamp": data.get("timestamp"),
                    "git_commit": data.get("git_commit"),
                    "summary": data.get("summary", {}),
                }
            )
        except Exception:
            continue
    return runs


@router.get("/api/bench/runs/{filename}")
async def get_bench_run(filename: str) -> dict[str, Any]:
    # Prevent path traversal
    safe_name = Path(filename).name
    target = RESULTS_DIR / safe_name
    if not target.exists() or target.suffix != ".json":
        raise HTTPException(status_code=404, detail="Benchmark run file not found")
    with open(target, encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


def _load_category_map() -> dict[str, str]:
    cats: dict[str, str] = {}
    splits_dir = DATASETS_DIR / "splits"
    if splits_dir.exists():
        for path in splits_dir.glob("*.jsonl"):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                        if row.get("id") and row.get("category"):
                            cats[str(row["id"])] = str(row["category"])
                    except json.JSONDecodeError:
                        continue
    return cats


def _infer_category(query_id: str, cat_map: dict[str, str]) -> str:
    if query_id in cat_map:
        return cat_map[query_id]
    if query_id.startswith("gsm8k"):
        return "math"
    if query_id.startswith("hr_"):
        return "high_risk"
    if query_id.startswith("faq"):
        return "easy"
    if query_id.startswith("arc"):
        return "reasoning"
    if query_id.startswith(("hotpot", "trivia")):
        return "rag_qa"
    return "other"


@router.get("/api/bench/runs/{filename}/analysis")
async def analyze_bench_run(filename: str) -> dict[str, Any]:
    """Compute per-category breakdown and reliability bins from a stored run file."""
    safe_name = Path(filename).name
    target = RESULTS_DIR / safe_name
    if not target.exists() or target.suffix != ".json":
        raise HTTPException(status_code=404, detail="Benchmark run file not found")
    with open(target, encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)

    results = data.get("results", [])
    cat_map = _load_category_map()
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    probs: list[float] = []
    labels: list[int] = []

    for r in results:
        cat = _infer_category(str(r.get("query_id", "")), cat_map)
        by_cat[cat].append(r)
        if r.get("confidence") is not None:
            probs.append(float(r["confidence"]))
            labels.append(1 if r.get("correct") else 0)

    categories: list[dict[str, Any]] = []
    for cat, items in sorted(by_cat.items()):
        acc = sum(1 for x in items if x.get("correct")) / len(items)
        avg_cost_1k = (sum(float(x.get("shadow_cost") or 0.0) for x in items) / len(items)) * 1000.0
        lats = sorted(float(x.get("latency_ms") or 0.0) for x in items)
        categories.append(
            {
                "category": cat,
                "count": len(items),
                "accuracy_pct": round(acc * 100.0, 1),
                "shadow_cost_per_1k": round(avg_cost_1k, 4),
                "p50_latency_ms": round(statistics.median(lats), 1) if lats else 0.0,
            }
        )

    reliability = compute_reliability_diagram(probs, labels, n_bins=5) if probs else []
    ece = compute_ece(probs, labels) if probs else None
    return {
        "file": safe_name,
        "system_id": data.get("system_id"),
        "split": data.get("split"),
        "categories": categories,
        "reliability_bins": reliability,
        "ece": ece,
    }


@router.post("/api/bench/run")
async def trigger_live_bench(req: LiveBenchRequest) -> dict[str, Any]:
    """Run a small live sample benchmark and store to /bench/results/."""
    import time

    from bench.scripts.run_benchmark import run_system

    state = get_app_state()
    try:
        run: BenchmarkRun = await run_system(
            system_id=req.system_id,
            split=req.split,
            max_queries=req.max_queries,
            concurrency=2,
            retriever=state.retriever,
            estimator=state.estimator,
            key_pool=state.key_pool,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    ts = time.strftime("%Y%m%d_%H%M%S")
    commit = get_git_commit() or "nogit"
    out_path = RESULTS_DIR / f"live_{ts}_{commit}_{req.system_id}_{req.split}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(run.model_dump_json(indent=2))

    return {
        "file": out_path.name,
        "run_id": run.run_id,
        "system_id": run.system_id,
        "summary": run.summary,
    }
