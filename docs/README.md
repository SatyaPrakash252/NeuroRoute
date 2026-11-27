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

## Documentation
- [ARCHITECTURE.md](file:///d:/SNH-AI-02/docs/ARCHITECTURE.md) — System architecture & data flow
- [DECISIONS.md](file:///d:/SNH-AI-02/docs/DECISIONS.md) — Engineering rationale & trade-offs
- [EXPLAINED.md](file:///d:/SNH-AI-02/docs/EXPLAINED.md) — Plain-language walkthrough of every module
- [DISCLOSURE.md](file:///d:/SNH-AI-02/docs/DISCLOSURE.md) — Models, APIs, datasets, licences & AI assistance
- [LIMITATIONS.md](file:///d:/SNH-AI-02/docs/LIMITATIONS.md) — Honest limitations & failure modes
- [DEMO_SCRIPT.md](file:///d:/SNH-AI-02/docs/DEMO_SCRIPT.md) — 3-minute hackathon demo walkthrough
