"""NeuroRoute — Benchmark runs listing & live sample trigger endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core.config import RESULTS_DIR, get_git_commit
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


@router.post("/api/bench/run")
async def trigger_live_bench(req: LiveBenchRequest) -> dict[str, Any]:
    """Run a small live sample benchmark and store to /bench/results/."""
    import time

    from bench.scripts.run_benchmark import run_system

    try:
        run: BenchmarkRun = await run_system(
            system_id=req.system_id,
            split=req.split,
            max_queries=req.max_queries,
            concurrency=2,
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
