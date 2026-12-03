# NeuroRoute — Self-Optimizing AI Inference Architecture

**SpectoV National Hackathon SNH'26 · AI Track · Problem SNH-AI-02**

NeuroRoute is a self-optimizing AI inference gateway that designs a typed computational DAG (`retrieve ∥ tool → llm → verify`) per request, executes it asynchronously under a budget, evaluates calibrated multi-signal confidence, escalates or safely abstains using Value-of-Computation stopping, and learns online via a LinUCB contextual bandit.

## Quick Start (<=10 Minutes from Fresh Clone)

```bash
# 1. Clone and enter repo
cd SNH-AI-02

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
- **Calibrated Confidence + VoC Controller**: Combines cross-family verifier support, self-consistency, tool agreement, retrieval grounding, logprobs, and router entropy; abstains on high-risk queries rather than hallucinating.
- **OpenAI-Compatible Drop-in Gateway**: `POST /v1/chat/completions` with `X-NeuroRoute-*` trace headers.
- **Safety & Resilience**: PII redaction before external calls, `<retrieved_context>` prompt-injection isolation, token-bucket rate limiting, per-provider circuit breakers, and semantic caching.

## Benchmark Results (Test Split, N=30)

All results generated from real stored run files in [`bench/results/`](file:///d:/SNH-AI-02/bench/results/) and committed with git SHA `6b2c8a5`.

| System | Accuracy | Shadow $/1k | p50 (ms) | p95 (ms) | ECE | Errors |
|--------|----------|-------------|----------|----------|-----|--------|
| B1 Always-Small | 83.33% | \$0.07 | 742 | 1719 | — | 0 |
| B2 Always-Large | 83.33% | \$3.30 | 867 | 5094 | — | 0 |
| B3 Fixed Pipeline | 86.67% | \$4.20 | 3265 | 9922 | 0.125 | 4 |
| B4 Static Rules | 83.33% | \$0.99 | 711 | 6969 | 0.180 | 3 |
| **B5 NeuroRoute** | 80.00% | \$1.10 | 851 | 6032 | **0.064** | **0** |
| **B6 NeuroRoute+Bandit** | **86.67%** | \$2.37 | 1586 | 6172 | 0.128 | 1 |

**B6 matches B3's accuracy (86.67%) at 43.5% lower cost and 2.1× lower p50 latency, with far fewer errors.**

> Dollar figures are indicative shadow prices from `pricing.yaml` — all inference runs on \$0 free tiers. See [DISCLOSURE.md](file:///d:/SNH-AI-02/docs/DISCLOSURE.md).

## Documentation
- [ARCHITECTURE.md](file:///d:/SNH-AI-02/docs/ARCHITECTURE.md) — System architecture & data flow
- [DECISIONS.md](file:///d:/SNH-AI-02/docs/DECISIONS.md) — Engineering rationale & trade-offs
- [EXPLAINED.md](file:///d:/SNH-AI-02/docs/EXPLAINED.md) — Plain-language walkthrough of every module
- [DISCLOSURE.md](file:///d:/SNH-AI-02/docs/DISCLOSURE.md) — Models, APIs, datasets, licences & AI assistance
- [LIMITATIONS.md](file:///d:/SNH-AI-02/docs/LIMITATIONS.md) — Honest limitations & failure modes
- [DEMO_SCRIPT.md](file:///d:/SNH-AI-02/docs/DEMO_SCRIPT.md) — 3-minute hackathon demo walkthrough
