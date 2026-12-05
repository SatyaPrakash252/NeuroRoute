# NeuroRoute — Hackathon Submission Copy (Verified Facts Only)

## Project Title
NeuroRoute — Adaptive Inference Pathway Router (`SNH-AI-02`)

## Problem Statement
Most LLM applications dispatch every prompt—from trivial FAQs and arithmetic to multi-hop QA and high-risk medical/legal questions—through the same fixed model or static RAG chain. Fixed small models fail or loop on hard/risky prompts, while fixed large+verify pipelines waste latency and token budget on easy requests.

## Target Users
- Application engineers and small teams running mixed-complexity chat, helpdesk, student-assistant, or triage workloads under tight latency/cost budgets.
- Operators hitting free-tier or burst RPM/RPD caps across multiple LLM APIs who need automatic cross-provider failover and auditable per-request traces.

## Solution Overview
NeuroRoute estimates prompt difficulty, domain risk, retrieval need, and tool eligibility in ~`6.2 ms` median overhead, selects a typed execution DAG (`T0`–`T4`: `retrieve ∥ tool -> llm -> verify` or self-consistency voting), scores terminal outputs via a calibrated multi-signal confidence engine (`Platt + Isotonic`), triggers bounded escalation or safe abstention via a Value-of-Computation controller, and updates arm selection online using a LinUCB bandit.

## Key Features
- **Typed DAG Pathway Planner (`T0`–`T4`)**: Parallel execution of safe AST calculator tools, FAISS + FastEmbed MiniLM retrieval, tiered LLMs, and cross-family verification.
- **Self-Supervised MSP Oracle**: Offline labeler finds the cheapest template solving each training query and trains safe JSON router/calibrator weights (`0` train/val/test leakage).
- **Online LinUCB Bandit + Policy Dial**: Adjusts route choices under workload shifts from cost, latency, confidence, and owner-scoped user feedback.
- **Calibrated Confidence & Abstention**: Combines cross-family verifier support, self-consistency, tool agreement, retrieval score, logprobs, and router entropy.
- **OpenAI-Compatible Gateway & Receipts**: Drop-in `POST /v1/chat/completions` endpoint returning `X-NeuroRoute-*` trace headers and owner-scoped `RouteReceipt` share links.
- **Hardened Execution & Honest Replay Mode**: Regex/Luhn PII redaction before external calls, XML delimiter sanitization, magic-byte upload sandboxing, header-based key auth, and labelled `Replay` fallback from `/bench/results/`.

## Tech Stack
- **Backend**: Python 3.11+, FastAPI, Uvicorn, Pydantic v2, httpx, aiosqlite (SQLite), FastEmbed (`all-MiniLM-L6-v2` ONNX), FAISS-cpu, scikit-learn, LightGBM, NumPy, RapidOCR.
- **Frontend**: React 18, TypeScript, Vite 5, Tailwind CSS, React Flow, Recharts, Framer Motion, Lucide Icons, IBM Plex Sans & Mono.
- **Providers**: Google AI Studio (`gemini-3.5-flash-lite`, `gemini-3.5-flash`, `gemini-2.5-flash`), Groq (`gpt-oss-20b`, `qwen3.8-27b`, `gpt-oss-120b`, `whisper-large-v3`), OpenRouter (`gemma-4-31b-it:free`, `gemma-4-26b-a4b-it:free`, `nemotron-3-ultra-550b-a55b:free`).

## Architecture / Workflow
1. Request enters `/v1/chat/completions` or `/api/route` through ASGI per-IP RPM, streaming byte caps, daily quotas, security headers, and optional Bearer API key auth.
2. `PIIShield` redacts emails, phones, SSNs, cards, Aadhaar, IPs, and tokens before embeddings or provider calls.
3. Caller-isolated semantic cache checks exact/near matches (`cosine >= 0.95`, bypassed on PII/multi-turn/forced runs).
4. `ComplexityEstimator` + `PathwayPlanner` + `LinUCB` pick `T0`–`T4`, executed asynchronously by `DAGExecutor` with per-provider circuit breakers and SSE updates.
5. `ConfidenceEngine` calibrates component signals; `Controller` stops, escalates, or abstains, persisting an owner-scoped `RouteReceipt` to SQLite.

## Repository & Demo Links
- **Public Repository**: `https://github.com/SatyaPrakash252/NeuroRoute` (release branch `master`, tag `v1.0-submission`)
- **Live Demo URL**: Local verification build runs at `http://localhost:5173` (dev) / `http://localhost:3000` (Docker Compose Nginx single-origin proxy). Update this field with your deployed URL (`Render`/`Fly`) after deploying.
- **Demo Video Link**: _Attach recorded 3-minute MP4 / unlisted link following `docs/DEMO_SCRIPT.md`._

## AI, Model & Dataset Details
- **Datasets**: `train=280`, `val=140`, `test=140` (`0` overlap across IDs and normalized queries) spanning GSM8K (MIT), ARC-Challenge (CC BY-SA 4.0), HotpotQA (CC BY-SA 4.0), TriviaQA (CC0), plus in-repo Easy FAQ (`30`, MIT) and High-Risk Safety/Medical/Legal (`30`, MIT).
- **Evaluated Evidence (`N = 30` matched test queries, commit `6b2c8a5`)**: `B6` (NeuroRoute+Bandit) matches `B3` (Fixed Pipeline) accuracy (`86.67%` vs `86.67%`, `+0.00 pp`) at `43.5%` lower shadow cost at public list prices (`95% CI [26.8%, 65.8%]`), `51.4%` lower median latency (`1585.5 ms` vs `3265.0 ms`, `95% CI [19.6%, 81.0%]`), and `1` vs `4` errors (`B5` achieves `0.0643` ECE, `B6` achieves `0.1275` ECE).
- **AI Coding Disclosure**: Built solo with agentic AI coding assistance (Antigravity) under human product direction, code review, and test verification (`82` pytest passing at `91.10%` core coverage; `2` vitest passing).
