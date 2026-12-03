"""NeuroRoute - Markdown report generator from /bench/results/*.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def generate_summary_markdown(results_dir: Path, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for path in sorted(results_dir.rglob("*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            summary = data.get("summary", {})
            rows.append(
                {
                    "file": path.name,
                    "system_id": data.get("system_id", "?"),
                    "split": data.get("split", "?"),
                    "git_commit": data.get("git_commit") or "-",
                    "count": summary.get("count", 0),
                    "accuracy": summary.get("accuracy", 0.0),
                    "cost_1k": summary.get("shadow_cost_per_1k", 0.0),
                    "p50_ms": summary.get("p50_latency_ms", 0.0),
                    "p95_ms": summary.get("p95_latency_ms", 0.0),
                    "ece": summary.get("ece", "-"),
                }
            )
        except Exception:
            continue

    lines = [
        "# NeuroRoute Benchmark Report",
        "",
        "Generated strictly from stored run files in `/bench/results/`.",
        "",
        "| System | Split | N | Accuracy | Shadow $/1k | p50 (ms) | p95 (ms) | ECE | Source File |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['system_id']} | {r['split']} | {r['count']} | {r['accuracy']:.2%} | "
            f"\\${r['cost_1k']:.4f} | {r['p50_ms']:.1f} | {r['p95_ms']:.1f} | {r['ece']} | `{r['file']}` |"
        )
    if not rows:
        lines.append(
            "| (none) | - | 0 | - | - | - | - | - | Run `make bench` with API keys in `.env` |"
        )

    out_path = output_dir / "SUMMARY.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", type=Path, default=PROJECT_ROOT / "bench" / "results")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "bench" / "reports")
    args = parser.parse_args()
    out = generate_summary_markdown(args.results_dir, args.output_dir)
    print(f"Wrote report to {out}")


if __name__ == "__main__":
    main()
