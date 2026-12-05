# NeuroRoute — Plain-Language Module Walkthrough

> A clear explanation of every module so anyone can explain how it works end-to-end.

## `backend/core/types.py` — Shared Data Contracts
Defines every structure passing through the system using Pydantic v2: `ComplexitySignals`, `PathwayPlan` (the DAG), `NodeResult` (cost/latency/signals per node), `RouteReceipt` (the full audit trail + counterfactual), and OpenAI-compatible request/response schemas.

## `backend/core/pii.py` — PII Shield & Delimiter Sanitizer
Runs **before** any text leaves the machine to an external API (across query text, multimodal message lists, `inline_context`, and OCR/STT upload outputs). Uses validated regular expressions (including Luhn checks for credit cards and area-code validation for SSNs, plus email, phone, IPv4, Aadhaar, and API tokens) to replace sensitive strings with `[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, etc. Also neutralizes closing `<retrieved_context>` / `<tool_result>` tags via `sanitize_prompt_delimiters`.

## `backend/providers/` — Multi-Provider Adapters, Key Pool & Circuit Breakers
- `base.py`: Common `ProviderAdapter` interface (`complete`, `stream`, error classification).
- `google_ai.py`, `groq.py`, `openrouter.py`: Concrete HTTP adapters using `httpx`.
- `circuit_breaker.py`: Tracks consecutive failures per provider (`CLOSED` → `OPEN` after N failures → `HALF_OPEN` probe after cooldown) so a dead provider never stalls requests.
- `key_pool.py`: Maintains token buckets (`RPM`, `RPD`, `TPM`, `TPD`) per provider and automatically fails over to the next healthy provider.

## `backend/core/executor.py` — Async DAG Executor
Takes a `PathwayPlan`, computes node dependencies (`in_degree`), and runs all ready nodes concurrently with `asyncio.gather`. Enforces per-node timeouts, retries with exponential backoff, overall budget caps, and streams live `SSENodeEvent` updates to the UI.

## `backend/nodes/` — Execution Building Blocks
- `tool.py`: AST-whitelisted calculator (`safe_eval_expr`) — never uses `eval()`.
- `retrieve.py`: Local MiniLM + FAISS vector search over the corpus, with lexical fallback.
- `llm.py`: Formats prompts with `<retrieved_context>` anti-injection delimiters and calls the selected tier via `KeyPool`.
- `verify.py`: Cross-family verifier returning a structured `{support, verdict, reason}` JSON score.
- `self_consistency.py`: Samples `k` answers in parallel and measures agreement.
- **Note on Multimodal**: Image OCR (`rapidocr-onnxruntime`) and audio STT (Groq Whisper Large V3) run via `/api/upload` before routing; `NodeType.VISION_LLM` is unimplemented.

## `backend/core/estimator.py` & `planner.py` — Complexity Estimator & Pathway Planner
- `estimator.py`: Computes 15 surface features (length, digit ratio, math ops, code markers, risk/retrieval/tool cues) + local MiniLM embeddings, predicts `ComplexitySignals`, and supports LightGBM/LogisticRegression fitting on MSP oracle labels.
- `planner.py`: Selects template `T0`–`T4` based on risk, signals, budget caps, policy dial, learned probabilities, or bandit recommendation, then materializes a typed `PathwayPlan` DAG.

## `backend/core/confidence.py` & `controller.py` — Confidence & Value-of-Computation Stopping
- `confidence.py`: Fuses verifier support, self-consistency agreement, tool agreement, retrieval grounding, logprob confidence, router certainty, and execution health; calibrates via logistic + isotonic regression and computes ECE.
- `controller.py`: Computes expected marginal confidence gain per marginal shadow dollar; stops when confidence meets the risk-specific threshold, escalates when VoC justifies it, or safely abstains on unverified high-risk queries.

## `backend/core/bandit.py` & `cache.py` — Online Adaptation & Semantic Cache
- `bandit.py`: Disjoint LinUCB contextual bandit updating arm parameters online from quality, cost savings, latency savings, and user thumbs-up/down feedback.
- `cache.py`: Exact + MiniLM cosine-similarity cache (`>= 0.95`) with TTL expiry and LRU eviction.

## `backend/core/orchestrator.py`, `replay.py` & `backend/api/` — End-to-End Pipeline & OpenAI Gateway
- `orchestrator.py`: Runs `PII Shield -> Replay check -> Cache -> Estimator -> Planner/Bandit -> DAGExecutor -> Confidence -> Controller -> Counterfactual -> RouteReceipt`. Router (`router_model.json`) and calibrator (`calibrator.json`) are loaded from safe JSON artifacts rather than `pickle`.
- `replay.py`: Replays verified recorded benchmark items from `bench/results/*.json` (labelled `replayed`) when Replay mode is enabled or when all live providers fail.
- `backend/api/`: FastAPI app protected by pure-ASGI streaming size/rate limits and optional `NEUROROUTE_API_KEY` Bearer auth, exposing `/v1/chat/completions`, `/api/route`, `/api/receipts/{request_id}`, `/api/stream/{id}`, `/api/feedback`, `/api/policy`, `/api/bench/*`, `/api/upload` (magic-byte verified OCR + Groq Whisper STT), and `/health`.

