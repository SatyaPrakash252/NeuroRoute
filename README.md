# NeuroRoute — Self-Optimizing AI Inference Architecture

**SpectoV National Hackathon SNH'26 · AI Track · Problem SNH-AI-02**

NeuroRoute is a self-optimizing AI inference gateway that designs a typed computational DAG (`retrieve ∥ tool → llm → verify`) per request, executes it asynchronously under a budget, evaluates calibrated multi-signal confidence, escalates or safely abstains using Value-of-Computation stopping, and learns online via a LinUCB contextual bandit.

## Live Product Screenshots

![NeuroRoute Live Execution Pathway Console](docs/screens/after_console.png)

![NeuroRoute Benchmark Lab Pareto and Stored Runs](docs/screens/after_bench.png)

> Real screenshots captured from headless Chrome against the running build (`docs/screens/` includes full before/after comparisons).

## Quick Start (<=10 Minutes from Fresh Clone)

```bash
# 1. Enter repository
cd SNH-AI-02-NeuroRoute

# 2. Configure free-tier API keys (no credit card required)
cp .env.example .env
# Edit .env and add at least one key:
#   GOOGLE_AI_STUDIO_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY

# 3. Install dependencies & download benchmark datasets
make setup

# 4. Run full verification gate (lint + tests + smoke benchmark)
make check

# 5. Start backend & Mission Control UI
make dev-backend   # terminal 1 (http://localhost:8000)
make dev-frontend  # terminal 2 (http://localhost:5173)
```

Or run with Docker:

```bash
docker-compose up --build
```

## Key Features

- **Pathway DAGs, Not Just Model Picking**: Typed execution graphs (`T0`–`T4`) with parallel retrieval/tool branches.
- **Minimum Sufficient Pathway (MSP) Oracle**: Self-supervised training labels finding the cheapest correct pathway per query, stored in safe JSON artifacts (`router_model.json`, `calibrator.json`).
- **Online LinUCB Bandit**: Adapts to traffic drift in real time from verifier confidence, cost, latency, and user feedback.
- **Calibrated Confidence + VoC Controller**: Combines cross-family verifier support, self-consistency, tool agreement, retrieval grounding, logprobs, and router entropy; abstains on high-risk queries rather than hallucinating.
- **OpenAI-Compatible Drop-in Gateway**: `POST /v1/chat/completions` with `X-NeuroRoute-*` trace headers and shareable `RouteReceipt` links.
- **Real Stored-Run Replay Mode**: Replays genuine recorded runs from `bench/results/` (strictly labelled `Replay`) when offline or when free-tier providers hit rate limits.
- **Security & Resilience**: PII + API token redaction before external calls, XML delimiter sanitization inside `<retrieved_context>`, upload magic-byte checks, optional `NEUROROUTE_API_KEY` Bearer auth, pure-ASGI streaming payload bounds, per-provider circuit breakers, and caller-isolated semantic caching.

## Benchmark Results (`N = 30` Matched Test Queries, Commit `6b2c8a5`)

All results come strictly from real stored run files in `bench/results/` (`bootstrap B = 10,000, seed = 42`, zero train/val/test leakage verified across `280/140/140` splits). Steady-state routing overhead (`ComplexityEstimator` + `PathwayPlanner`) measured at **6.18 ms median / 13.49 ms p95** (`0.39%` of B6 latency).

| System | Accuracy (95% CI) | Shadow $/1k (list prices) | p50 (ms) | p95 (ms) | ECE | Errors | Raw Run |
|--------|-------------------|---------------------------|----------|----------|-----|--------|---------|
| B1 Always-Small | 83.33% (`70.0%`–`96.7%`) | $0.0717 | 742.5 | 1719.0 | — | 0 | [`B1_test.json`](bench/results/20261127_190408_6b2c8a5_B1_test.json) |
| B2 Always-Large | 83.33% (`70.0%`–`96.7%`) | $3.2973 | 867.0 | 5094.0 | — | 0 | [`B2_test.json`](bench/results/20261127_190408_6b2c8a5_B2_test.json) |
| B3 Fixed Pipeline | 86.67% (`73.3%`–`96.7%`) | $4.2033 | 3265.0 | 9922.0 | 0.125 | 4 | [`B3_test.json`](bench/results/20261127_190408_6b2c8a5_B3_test.json) |
| B4 Static Rules | 83.33% (`70.0%`–`96.7%`) | $0.9947 | 711.0 | 6969.0 | 0.180 | 3 | [`B4_test.json`](bench/results/20261127_190408_6b2c8a5_B4_test.json) |
| **B5 NeuroRoute** | 80.00% (`63.3%`–`93.3%`) | $1.0976 | 851.0 | 6032.0 | **0.064** | **0** | [`B5_test.json`](bench/results/20261127_190408_6b2c8a5_B5_test.json) |
| **B6 NeuroRoute+Bandit** | **86.67%** (`73.3%`–`96.7%`) | $2.3738 | 1585.5 | 6172.0 | 0.128 | 1 | [`B6_test.json`](bench/results/20261127_190408_6b2c8a5_B6_test.json) |

**Headline (`N = 30`):** B6 matches B3's accuracy (`86.67%` vs `86.67%`, paired delta `+0.00 pp`) at **43.5% lower shadow cost at public list prices** (`95% CI [26.4%, 65.8%]`) and **51.4% lower median latency** (`1585.5 ms` vs `3265.0 ms`, `95% CI [19.9%, 80.9%]`), with 1 vs 4 provider errors.

> **Honest Limitations:** (1) `N = 30` yields wide overlapping CIs; (2) `B1` beats `B5` on accuracy (`83.33%` vs `80.00%`) at ~33x lower shadow cost than `B6`, and spot-checking (`JUDGE_SPOT_CHECK.md`, `95%` agreement on `B6`, `85%` on `B1`) shows `B1` suffered two deterministic-scorer false negatives — `B6`'s real edge is cross-family verified safety on high-risk queries and avoiding `B1`'s refusal loop (`hr_leg_01`); (3) `B6` test ECE (`0.1275`) exceeds the `0.08` target (`B5` meets it at `0.0643`); (4) all dollar costs are **shadow cost at public list prices** from `backend/pricing.yaml` while inference ran on $0 free tiers. See [`bench/reports/SUMMARY.md`](bench/reports/SUMMARY.md) and [`bench/reports/JUDGE_SPOT_CHECK.md`](bench/reports/JUDGE_SPOT_CHECK.md).

## Prior Art vs. NeuroRoute

| System | Unit of Decision | Retrieval / Tool / Verify Planning | Confidence Calibration & Escalation | Online Adaptation |
|---|---|---|---|---|
| **RouteLLM** (LMSYS) | Single model pair (weak vs strong LLM) | No (prompt passed as-is) | Threshold on router score only | Offline matrix factorization / classifier |
| **Not Diamond** | Model / API endpoint | Caller-managed | Static score routing | Offline eval-driven weights |
| **OpenRouter Auto** | Hosted model fallback list | No | Provider availability / fallback | Managed SaaS |
| **Martian** | Model router | Limited / caller-managed | Router confidence only | Managed SaaS |
| **Cloud Provider Routers** (e.g., AWS/GCP model routers) | Vendor-locked model tiers | Separate services | Vendor safety filters | Vendor-managed |
| **LiteLLM Rules** | Static YAML rules / fallback weights | Proxy retries only | HTTP status fallback | Manual config |
| **NeuroRoute (this repo)** | **Typed DAG Pathway (`T0`–`T4`)** | Plans `retrieve ∥ tool → llm → verify` / voting | Multi-signal Platt+Isotonic score triggers escalation or abstention | Contextual LinUCB bandit from runtime signals + feedback |

## Documentation

- [`bench/reports/SUMMARY.md`](bench/reports/SUMMARY.md) — Regenerated full report, CIs & per-category tables (`make bench-report`)
- [`bench/reports/JUDGE_SPOT_CHECK.md`](bench/reports/JUDGE_SPOT_CHECK.md) — Split integrity & `20/20` human spot-check
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — System architecture & data flow
- [`docs/DECISIONS.md`](docs/DECISIONS.md) — Engineering rationale & trade-offs
- [`docs/EXPLAINED.md`](docs/EXPLAINED.md) — Plain-language walkthrough of every module
- [`docs/DISCLOSURE.md`](docs/DISCLOSURE.md) — Models, APIs, datasets, licences & AI assistance
- [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) — Honest limitations & failure modes
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) — 3-minute hackathon demo walkthrough
