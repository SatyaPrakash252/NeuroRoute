# NeuroRoute — Self-Optimizing AI Inference Architecture

**SpectoV National Hackathon SNH'26 · AI Track · Problem SNH-AI-02**

NeuroRoute is a self-optimizing AI inference gateway that designs a typed computational DAG (`retrieve ∥ tool → llm → verify`) per request, executes it asynchronously under a budget, evaluates calibrated multi-signal confidence, escalates or safely abstains using Value-of-Computation stopping, and learns online via a LinUCB contextual bandit.

## Quick Start (<=10 Minutes from Fresh Clone)

```bash
# 1. Clone and enter repo
git clone https://github.com/SatyaPrakash252/NeuroRoute.git
cd NeuroRoute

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
- **Minimum Sufficient Pathway (MSP) Oracle**: Self-supervised training labels finding the cheapest correct pathway per query.
- **Online LinUCB Bandit**: Adapts to traffic drift in real time from verifier confidence, cost, latency, and user feedback.
- **Calibrated Confidence + VoC Controller**: Combines 7 normalized runtime signals (cross-family verifier support, self-consistency, tool agreement, execution health, retrieval grounding, logprobs, and router certainty); abstains on high-risk queries rather than hallucinating.
- **OpenAI-Compatible Drop-in Gateway**: `POST /v1/chat/completions` with `X-NeuroRoute-*` trace headers.
- **Safety & Resilience**: PII redaction before external calls, `<retrieved_context>` prompt-injection isolation, token-bucket rate limiting, per-provider circuit breakers, and semantic caching.

## Benchmark Results (Test Split, N = 30, Commit `6b2c8a5`)

All results generated from real stored run files in [`../bench/results/`](../bench/results/) (`bootstrap B = 10,000, seed = 42`).

| System | Accuracy (95% CI) | Shadow $/1k (list prices) | p50 (ms) | p95 (ms) | ECE | Errors |
|--------|-------------------|---------------------------|----------|----------|-----|--------|
| B1 Always-Small | 83.33% (`70.0%`–`96.7%`) | \$0.0717 | 742.5 | 1719.0 | — | 0 |
| B2 Always-Large | 83.33% (`70.0%`–`96.7%`) | \$3.2973 | 867.0 | 5094.0 | — | 0 |
| B3 Fixed Pipeline | 86.67% (`73.3%`–`96.7%`) | \$4.2033 | 3265.0 | 9922.0 | 0.125 | 4 |
| B4 Static Rules | 83.33% (`70.0%`–`96.7%`) | \$0.9947 | 711.0 | 6969.0 | 0.180 | 3 |
| **B5 NeuroRoute** | 80.00% (`63.3%`–`93.3%`) | \$1.0976 | 851.0 | 6032.0 | **0.064** | **0** |
| **B6 NeuroRoute+Bandit** | **86.67%** (`73.3%`–`96.7%`) | \$2.3738 | 1585.5 | 6172.0 | 0.128 | 1 |

**Headline (`N = 30`):** B6 matches B3 accuracy (`86.67%`) at 43.5% lower shadow cost at public list prices and 51.4% lower median p50 latency, with `1` vs `4` errors (`N = 30` CIs overlap; see [`SUMMARY.md`](../bench/reports/SUMMARY.md) & [`JUDGE_SPOT_CHECK.md`](../bench/reports/JUDGE_SPOT_CHECK.md)).

> Dollar figures are indicative shadow prices at public list rates from `backend/pricing.yaml` — all inference ran on \$0 free tiers. See [DISCLOSURE.md](DISCLOSURE.md).

## Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md) — System architecture & data flow
- [DECISIONS.md](DECISIONS.md) — Engineering rationale & trade-offs
- [EXPLAINED.md](EXPLAINED.md) — Plain-language walkthrough of every module
- [DISCLOSURE.md](DISCLOSURE.md) — Models, APIs, datasets, licences & AI assistance
- [LIMITATIONS.md](LIMITATIONS.md) — Honest limitations & failure modes
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md) — Sub-5-minute SNH'26 demo walkthrough & web demo playbook
- [JUDGE_QA.md](JUDGE_QA.md) — 40 likely judge questions & honest answers
- [SUBMISSION_FIELDS.md](SUBMISSION_FIELDS.md) — Hackathon submission form fields
