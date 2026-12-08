# NeuroRoute — Self-Optimizing AI Inference Architecture

[![Live Demo](https://img.shields.io/badge/Live_Demo-neuroroute--snh26.netlify.app-14b8a6?logo=netlify)](https://neuroroute-snh26.netlify.app)
[![NeuroRoute CI](https://github.com/SatyaPrakash252/NeuroRoute/actions/workflows/ci.yml/badge.svg)](https://github.com/SatyaPrakash252/NeuroRoute/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b.svg)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-14b8a6.svg)

**SpectoV National Hackathon SNH'26 · AI Track · Problem SNH-AI-02**

> **[Live Web Demo](https://neuroroute-snh26.netlify.app)** · **[Live API Docs](https://neuroroute-api-kt7z.onrender.com/docs)** · **[Submission Deck (PDF)](deck/NeuroRoute_SNH26.pdf)** · **[Deploy Guide (`render.yaml` / `netlify.toml`)](DEPLOY.md)** · **[Benchmarks (`N = 30`)](bench/reports/SUMMARY.md)** · **[Limitations](docs/LIMITATIONS.md)**
>
> *(Live UI runs on Netlify across `/`, `/arena`, `/bench`, `/optimize`, `/gateway`, and `/about`, backed by a `512 MB`-safe Render Free Tier Docker API (`int8_onnx_v2`). First API request after idle wakes the container (~25–35s), while interactive stored benchmarks and labeled **Replay** fallback load immediately from static archive.)*

Production LLM applications waste money and latency by running every prompt through the same fixed pipeline—sending trivial greetings to expensive reasoning models while skipping verification on medical or legal queries. **NeuroRoute** solves this by inspecting each request in ~6 ms (INT8 ONNX MiniLM / FastEmbed + surface heuristics), planning a typed execution DAG (`retrieve ∥ tool → llm → verify` across templates `T0`–`T4`), running a calibrated confidence check (`Platt + Isotonic`) that triggers Value-of-Computation escalation or safe abstention, and adapting online via a contextual LinUCB bandit—exposed through both a drop-in OpenAI-compatible `/v1/chat/completions` gateway and an instrument-panel console.

## Live Product Screenshots

![NeuroRoute Live Execution Pathway Console](docs/screens/after_console.png)

![NeuroRoute Benchmark Lab Pareto and Stored Runs](docs/screens/after_bench.png)

> Real screenshots captured from headless Chrome against the running build (`docs/screens/` includes full before/after desktop and mobile captures).

## Architecture

```mermaid
flowchart TD
    IN["Ingress: /v1/chat/completions or /api/route"] --> SEC["RateLimit, Size Guard & SecurityHeaders"]
    SEC --> PII["PII Shield + Delimiter Sanitizer"]
    PII --> CACHE{"Semantic Cache (isolated by caller)"}
    CACHE -->|Hit| REC["RouteReceipt (owner-scoped)"]
    CACHE -->|Miss| EST["Complexity Estimator (15 features + MiniLM + LR/LGBM)"]
    EST --> PLAN["Pathway Planner (T0-T4) + LinUCB Bandit + Policy Dial"]
    PLAN --> EXEC["Async DAG Executor (parallel branches, timeouts, SSE)"]
    EXEC --> CONF["Calibrated Confidence Engine (Platt + Isotonic)"]
    CONF --> CTRL{"VoC Controller: Stop / Escalate / Abstain"}
    CTRL -->|Escalate| PLAN
    CTRL -->|Stop or Abstain| REC
    REC --> DB["SQLite (owner-scoped receipts, node_runs, feedback, bandit_state)"]
```

## Quick Start (<=10 Minutes from Fresh Clone)

```bash
# 1. Clone and enter repository
git clone https://github.com/SatyaPrakash252/NeuroRoute.git
cd NeuroRoute

# 2. Configure free-tier API keys (no credit card required)
cp .env.example .env
# Edit .env and add at least one key:
#   GOOGLE_AI_STUDIO_API_KEY, GROQ_API_KEY, OPENROUTER_API_KEY

# 3. Install pinned dependencies & download benchmark datasets
python -m pip install -r requirements.lock
python -m pip install -e ".[dev]" --no-deps
cd frontend && npm ci && cd ..
python bench/scripts/download_datasets.py

# 4. Run lint and tests
python -m ruff check backend bench tests scripts
python -m mypy backend --ignore-missing-imports
python -m pytest tests/ --cov=backend/core --cov-fail-under=80
cd frontend && npm run lint && npm run typecheck && npm run test && cd ..

# 5. Start backend & console UI
python -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000   # terminal 1
cd frontend && npm run dev                                          # terminal 2 (http://localhost:5173)
```

Or run on one origin with Docker, or split-host via [`render.yaml`](render.yaml) + [`netlify.toml`](netlify.toml) (see [`DEPLOY.md`](DEPLOY.md)):

```bash
docker compose up --build   # Frontend + Nginx proxy at http://localhost:5173
```

## Verification & Quality Gates

- **Backend**: `88` pytest tests passing at `91.13%` coverage of `backend/core/` (security, IDOR, prompt injection, failure injection, CORS headers, INT8 ONNX/NumPy RAG fallback, Replay fallback, SQLite, circuit breakers); `mypy` (`47` files, 0 issues); `ruff check` & `ruff format --check` (`68` files, 0 issues).
- **Frontend**: `eslint`, `tsc --noEmit`, `vitest` (`2` tests), production `vite build`, and deep-linked SPA routes verified live across all six tabs on Netlify.
- **Presentation**: [`deck/NeuroRoute_SNH26.pdf`](deck/NeuroRoute_SNH26.pdf) (`11` slides built reproducibly from `/bench/results`, `neuroroute.db`, and `git log` via [`deck/build.py`](deck/build.py); sources mapped in [`deck/SOURCES.md`](deck/SOURCES.md)).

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

**Headline (`N = 30`):** B6 matches B3's accuracy (`86.67%` vs `86.67%`, paired delta `+0.00 pp`) at **43.5% lower shadow cost at public list prices** (`95% CI [26.8%, 65.8%]`) and **51.4% lower median latency** (`1585.5 ms` vs `3265.0 ms`, `95% CI [19.6%, 81.0%]`), with `1` vs `4` provider errors.

### Reproducing Benchmarks & Reports

```bash
# Regenerate all tables, bootstrap 95% CIs, and per-category summaries from stored runs (offline):
python bench/scripts/generate_reports.py --results-dir bench/results --output-dir bench/reports

# Re-run live benchmark across all systems (uses live API keys in .env; subject to free-tier RPD):
python bench/scripts/run_benchmark.py --all-systems --split test --max-queries 30
python bench/scripts/run_ablations.py --split test
python bench/scripts/generate_reports.py --results-dir bench/results --output-dir bench/reports
```

## HTTP API (Including OpenAI-Compatible Gateway)

| Endpoint | Purpose |
|---|---|
| `POST /v1/chat/completions` | Drop-in OpenAI-compatible gateway (`stream` supported; emits `X-NeuroRoute-Receipt-Id`, `X-NeuroRoute-Shadow-Cost`, `X-NeuroRoute-Latency-Ms`, `X-NeuroRoute-Confidence`, `X-NeuroRoute-Template`) |
| `POST /api/route` | Route request returning answer + full `RouteReceipt` DAG/escalation trace (`replay: true` replays stored runs) |
| `GET /api/stream/{request_id}` | Server-Sent Events (`node_start`, `node_complete`, `escalation`, `done`) |
| `GET /api/receipts` / `GET /api/receipts/{id}` | Owner-scoped stored receipts + HMAC capability links via `/api/receipts/{id}/share` |
| `POST /api/upload` | Sandboxed OCR (`rapidocr-onnxruntime`) / STT (`whisper-large-v3`) with magic-byte checks & PII redaction |
| `POST /api/feedback`, `GET/POST /api/policy` | Bandit reward updates & policy quality-bias dial (`0.0`–`1.0`) |
| `GET /api/bench/runs`, `/analysis`, `POST /api/bench/run` | Inspect stored JSON benchmarks, calibration diagrams, and run small `val` samples |
| `GET /health`, `GET /api/router/state` | Provider circuit-breaker health, cache stats, and LinUCB bandit state |

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="neuroroute-demo")
resp = client.chat.completions.create(
    model="neuroroute-auto",
    messages=[{"role": "user", "content": "What is 144 divided by 12?"}],
)
print(resp.choices[0].message.content)
```

## Prior Art vs. NeuroRoute

| System | Unit of Decision | Retrieval / Tool / Verify Planning | Confidence Calibration & Escalation | Online Adaptation |
|---|---|---|---|---|
| **RouteLLM** (LMSYS) | Single model pair (weak vs strong LLM) | No (prompt passed as-is) | Threshold on router score only | Offline matrix factorization / classifier |
| **Not Diamond** | Model / API endpoint | Caller-managed | Static score routing | Offline eval-driven weights |
| **OpenRouter Auto** | Hosted model fallback list | No | Provider availability / fallback | Managed SaaS |
| **Martian** | Model router | Limited / caller-managed | Router confidence only | Managed SaaS |
| **Cloud Provider Routers** | Vendor-locked model tiers | Separate services | Vendor safety filters | Vendor-managed |
| **LiteLLM Rules** | Static YAML rules / fallback weights | Proxy retries only | HTTP status fallback | Manual config |
| **NeuroRoute (this repo)** | **Typed DAG Pathway (`T0`–`T4`)** | Plans `retrieve ∥ tool → llm → verify` / voting | Multi-signal Platt+Isotonic score triggers escalation or abstention | Contextual LinUCB bandit from runtime signals + feedback |

## Honest Limitations

- **Subsample size (`N = 30` of `140` test queries)**: Bootstrap 95% CIs overlap across `B1`–`B6`, and paired `B6`-vs-`B3` per-query correctness differs on `0/30` items (`26/30` both).
- **`B1` Always-Small competitiveness**: `B1` (`83.33%`, `$0.0717/1k`, `742.5 ms`) beats `B5` (`80.00%`) overall and suffered two deterministic-scorer false negatives on human spot-check; `B6`'s clear advantage is verified safety on high-risk queries and avoiding `B1`'s policy refusal loop (`hr_leg_01`).
- **Calibration (`B6 ECE = 0.1275`)**: Exceeds the `0.08` target (`B5` meets it at `0.0643`) due to overfitting `calibrator.json` (`0.0017` on `val`) and high confidence on verified failed/refused outputs.
- **Indicative shadow costs**: All dollar numbers are **shadow cost at public list prices** (`backend/pricing.yaml`); inference ran on `$0` free tiers subject to RPM/RPD caps.
- **Unfinished items**: `ablation_no_estimator` and `ablation_no_verifier` were not run; in-DAG `VISION_LLM` is unimplemented (`OCR`/`STT` run via `/api/upload` only). See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) and [`bench/reports/JUDGE_SPOT_CHECK.md`](bench/reports/JUDGE_SPOT_CHECK.md).

## Documentation & License

- [`DEPLOY.md`](DEPLOY.md) · [`render.yaml`](render.yaml) · [`netlify.toml`](netlify.toml) — Split & Docker deployment configuration
- [`deck/NeuroRoute_SNH26.pdf`](deck/NeuroRoute_SNH26.pdf) · [`deck/SOURCES.md`](deck/SOURCES.md) — Official 11-slide submission deck & verified number provenance
- [`bench/reports/SUMMARY.md`](bench/reports/SUMMARY.md) · [`bench/reports/JUDGE_SPOT_CHECK.md`](bench/reports/JUDGE_SPOT_CHECK.md)
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/DECISIONS.md`](docs/DECISIONS.md) · [`docs/EXPLAINED.md`](docs/EXPLAINED.md)
- [`docs/DISCLOSURE.md`](docs/DISCLOSURE.md) · [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md)

Released under the [MIT License](LICENSE).
