"""NeuroRoute — Stored-run Replay store (Truth over Theatre).

Replays REAL recorded runs from `/bench/results/*.json` matched against dataset splits.
Used only when the user explicitly selects Replay mode or when all live providers fail.
Every replayed response carries `flags=["replayed"]` and cites the exact source run file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from backend.core.config import DATASETS_DIR, RESULTS_DIR, get_git_commit
from backend.core.planner import PathwayPlanner
from backend.core.types import (
    Budget,
    ComplexitySignals,
    ConfidenceReport,
    Counterfactual,
    NodeResult,
    NodeStatus,
    PolicyDial,
    ReceiptTotals,
    RouteReceipt,
)

_TOKEN_RE = re.compile(r"\w+")


@dataclass
class ReplayRecord:
    query_id: str
    query: str
    answer: str
    system_id: str
    template_used: str
    shadow_cost: float
    latency_ms: float
    tokens_total: int
    confidence: float | None
    abstained: bool
    source_file: str
    run_id: str
    git_commit: str | None


class ReplayStore:
    """Loads real stored benchmark runs for honest Replay fallback."""

    def __init__(
        self,
        results_dir: Path | None = None,
        datasets_dir: Path | None = None,
    ) -> None:
        self.results_dir = results_dir or RESULTS_DIR
        self.datasets_dir = datasets_dir or DATASETS_DIR
        self._records: list[ReplayRecord] | None = None

    def _load_query_map(self) -> dict[str, str]:
        qmap: dict[str, str] = {}
        splits_dir = self.datasets_dir / "splits"
        if splits_dir.exists():
            for path in sorted(splits_dir.glob("*.jsonl")):
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            item = json.loads(line)
                            qid = str(item.get("id", ""))
                            qtext = str(item.get("query", ""))
                            if qid and qtext:
                                qmap[qid] = qtext
                        except json.JSONDecodeError:
                            continue
        return qmap

    def _ensure_loaded(self) -> list[ReplayRecord]:
        if self._records is not None:
            return self._records

        qmap = self._load_query_map()
        records: list[ReplayRecord] = []
        if self.results_dir.exists():
            # Prefer B6/B5 runs first, then newest timestamps
            files = sorted(self.results_dir.glob("*.json"), reverse=True)
            files.sort(key=lambda p: (0 if "_B6_" in p.name else 1 if "_B5_" in p.name else 2,))
            for path in files:
                try:
                    with open(path, encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    continue
                sys_id = str(data.get("system_id", ""))
                run_id = str(data.get("run_id", ""))
                commit = data.get("git_commit")
                for r in data.get("results", []):
                    ans = r.get("answer")
                    qid = str(r.get("query_id", ""))
                    qtext = qmap.get(qid, "")
                    if not ans or not qtext or r.get("error"):
                        continue
                    records.append(
                        ReplayRecord(
                            query_id=qid,
                            query=qtext,
                            answer=str(ans),
                            system_id=sys_id,
                            template_used=str(r.get("template_used") or "T2_rag_medium"),
                            shadow_cost=float(r.get("shadow_cost") or 0.0),
                            latency_ms=float(r.get("latency_ms") or 0.0),
                            tokens_total=int(r.get("tokens_total") or 0),
                            confidence=(
                                float(r["confidence"]) if r.get("confidence") is not None else None
                            ),
                            abstained=bool(r.get("abstained", False)),
                            source_file=path.name,
                            run_id=run_id,
                            git_commit=str(commit) if commit else None,
                        )
                    )
        self._records = records
        return records

    def find_match(
        self,
        query: str,
        allow_fallback: bool = False,
        preferred_system_id: str | None = None,
    ) -> ReplayRecord | None:
        """Find exact or highest token-overlap recorded query (optionally filtering system_id)."""
        records = self._ensure_loaded()
        if not records:
            return None

        pool = (
            [r for r in records if r.system_id == preferred_system_id]
            if preferred_system_id
            else records
        )
        if not pool:
            pool = records

        norm = " ".join(query.strip().lower().split())
        for rec in pool:
            if " ".join(rec.query.strip().lower().split()) == norm:
                return rec

        q_tokens = set(_TOKEN_RE.findall(norm))
        best_rec: ReplayRecord | None = None
        best_score = 0.0
        if q_tokens:
            for rec in pool:
                r_tokens = set(_TOKEN_RE.findall(rec.query.lower()))
                if not r_tokens:
                    continue
                jaccard = len(q_tokens & r_tokens) / len(q_tokens | r_tokens)
                if jaccard > best_score:
                    best_score = jaccard
                    best_rec = rec

        if best_rec is not None and best_score >= 0.25:
            return best_rec
        return pool[0] if allow_fallback else None

    def build_receipt(
        self,
        request_id: str,
        query: str,
        signals: ComplexitySignals,
        rec: ReplayRecord,
        budget: Budget,
        policy: PolicyDial,
        extra_flags: list[str] | None = None,
        fixed_cost: float = 0.02,
        fixed_latency_ms: float = 2500.0,
    ) -> RouteReceipt:
        """Construct an honest RouteReceipt from a stored benchmark record."""
        flags = list(extra_flags or [])
        if "replayed" not in flags:
            flags.append("replayed")
        if rec.abstained and "abstained" not in flags:
            flags.append("abstained")

        planner = PathwayPlanner()
        plan = planner.build_plan(
            request_id=request_id,
            query=query,
            signals=signals,
            template_id=rec.template_used,
            budget=budget,
            policy=policy,
        )
        plan.planner_version = "replay-v1"
        node_results: list[NodeResult] = []
        for idx, node in enumerate(plan.nodes):
            is_last = idx == len(plan.nodes) - 1
            node_results.append(
                NodeResult(
                    id=node.id,
                    type=node.type,
                    status=NodeStatus.SUCCESS,
                    latency_ms=rec.latency_ms if is_last else 0.0,
                    tokens_in=rec.tokens_total if is_last else 0,
                    shadow_cost=rec.shadow_cost if is_last else 0.0,
                    model_id=f"replay:{rec.system_id}",
                    output_ref=f"replayed from {rec.source_file}",
                )
            )
        conf_val = rec.confidence if rec.confidence is not None else 0.80
        savings_pct = (
            ((fixed_cost - rec.shadow_cost) / fixed_cost) * 100.0 if fixed_cost > 0 else 0.0
        )
        lat_savings = (
            ((fixed_latency_ms - rec.latency_ms) / fixed_latency_ms) * 100.0
            if fixed_latency_ms > 0
            else 0.0
        )
        header = (
            f"[Replay from {rec.source_file} ({rec.system_id}, commit {rec.git_commit or 'local'}) "
            f'matched query: "{rec.query}"]\n\n'
        )
        return RouteReceipt(
            request_id=request_id,
            query=query,
            answer=f"{header}{rec.answer}",
            plans=[plan],
            node_results=node_results,
            escalations=[],
            totals=ReceiptTotals(
                shadow_cost=rec.shadow_cost,
                latency_ms=rec.latency_ms,
                tokens_in=rec.tokens_total,
                tokens_out=0,
                nodes_executed=len(node_results),
            ),
            confidence=ConfidenceReport(
                final=conf_val,
                raw=conf_val,
                components={"replayed_run": 1.0},
                calibrated=rec.confidence is not None,
            ),
            counterfactual=Counterfactual(
                fixed_cost=round(fixed_cost, 6),
                fixed_latency=round(fixed_latency_ms, 2),
                savings_pct=round(savings_pct, 2),
                latency_savings_pct=round(lat_savings, 2),
                source="estimated",
            ),
            provenance=[f"replay:{rec.source_file}@{rec.git_commit or 'local'}"],
            flags=flags,
            git_commit=get_git_commit(),
        )
