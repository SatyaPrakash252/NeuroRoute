# NeuroRoute — Architecture & Design Decisions

> Why each technical choice was made, alternatives considered, and trade-offs.

## D1. Typed Execution DAGs Instead of Single-Model Routing
- **Choice**: Pathway Planner emits a typed DAG (`retrieve ∥ tool → llm → verify`) executed asynchronously.
- **Why**: Real inference workloads don't just choose "small vs. large model." A math query needs a sandboxed calculator (`T0`/`T1`), a multi-hop factual query needs retrieval (`retrieve ∥ T2`), and a medical/legal query needs cross-family verification (`T3 → V`).
- **Trade-off**: Slightly more complex executor vs. simple `if/else` model dispatch, mitigated by a clean topological `DAGExecutor` in ~200 lines.

## D2. Minimum Sufficient Pathway (MSP) Oracle Labels
- **Choice**: Run training queries across all candidate templates (`T0`–`T4`), score correctness, and label each query with the **cheapest template that answered correctly**.
- **Why**: Eliminates hand-labeling of difficulty/routing targets and directly aligns the router's objective with the Pareto frontier (minimum cost at preserved accuracy).

## D3. `fastembed` (ONNX) + `faiss-cpu` Over `sentence-transformers` (PyTorch) + Chroma
- **Choice**: `fastembed` (`all-MiniLM-L6-v2` ONNX) + `faiss-cpu` with a lexical fallback.
- **Why**: PyTorch + `sentence-transformers` adds >2 GB of dependencies and blows past Render's 512 MB free-tier RAM ceiling. ONNX Runtime keeps RAM and container footprint minimal while running fast on CPU.

## D4. Shadow Pricing (`pricing.yaml`)
- **Choice**: Report indicative "shadow $" alongside real token counts and relative compute units.
- **Why**: All inference runs on $0 free tiers (Google AI Studio, Groq, OpenRouter). Reporting "$0.00" everywhere hides cost differences between small and large models. Using public list prices for equivalent tiers makes the cost-quality Pareto curve legible without claiming actual spend.

## D5. Cross-Family Verification
- **Choice**: `verify` node prioritizes a model from a different provider/model family than the answerer (e.g., Gemini answered → Qwen/GPT-OSS verifies).
- **Why**: Same-model self-critique suffers from correlated blind spots and sycophancy.

## D6. SQLite (`aiosqlite`) Over Postgres
- **Choice**: Single-file SQLite database via `aiosqlite`.
- **Why**: Zero external database infrastructure, survives restarts locally, and avoids Render's 30-day free Postgres expiration.

## D7. LinUCB Disjoint Contextual Bandit Over Thompson Sampling
- **Choice**: Disjoint LinUCB over pathway template arms (`T1`–`T4`) with a 7-dim context vector (`intercept`, `difficulty`, `risk`, `p_retrieval`, `p_tool`, `est_tokens`, `quality_bias`).
- **Why**: Closed-form ridge regression updates (`A += xx^T`, `b += rx`) are fast, deterministic, easy to persist/inspect, and straightforward to explain to judges.

## D8. Platt Scaling + Isotonic Calibration
- **Choice**: Logistic regression followed by isotonic regression on held-out validation outputs.
- **Why**: Raw weighted heuristics over verifier/logprob/agreement signals are typically poorly calibrated; two-stage calibration gives well-behaved probabilities for Value-of-Computation stopping and ECE reporting.

## D9. Model Selection (November 2026 Free Tiers)
- **Choice**: T1 `gemini-3.5-flash-lite` / `gpt-oss-20b`, T2 `gemini-3.5-flash` / `qwen3.8-27b` / `gemma-4-31b-it:free`, T3 `gemini-2.5-flash` (thinking) / `gpt-oss-120b` / `nemotron-3-ultra:free`, V cross-family from `gpt-oss-20b` / `gemini-3.5-flash` / `gemma-4-26b-a4b-it:free`.
- **Why**: Prior models (`gemini-2.0-flash-lite`, `gemini-2.0-flash`, `gemini-2.5-flash-preview-05-20`) were deprecated by Google as of late Nov 2026. We verified every model via live API calls and confirmed free-tier availability. `gemini-3.1-pro-preview` appeared in the API but had quota=0 on free tier — excluded.
- **Trade-off**: Free tier imposes strict RPM/RPD limits, so we rotate across 3 providers per tier and use circuit breakers + failover.

## D10. Unverified Confidence Cap at 0.84
- **Choice**: Raw confidence for single-shot LLM responses without verifier, self-consistency, tool-agreement, or retrieval-grounding signals is capped at 0.84.
- **Why**: Our calibration curve maps raw ≥ 0.88 → calibrated ≈ 0.99 (appropriate for verified paths). Without the cap, a single uncorroborated LLM response with high `execution_health` and `router_certainty` would score raw ≈ 0.95 → calibrated ≈ 0.99, indistinguishable from a verified answer. Capping at 0.84 (→ calibrated ≈ 0.83) maintains clean separation between verified and unverified confidence bands.

## D11. SKIPPED ≠ ERROR for Optional Tool Nodes
- **Choice**: When the tool node (calculator) finds no arithmetic expression to evaluate, it returns `SKIPPED` instead of `ERROR`. The DAG executor treats `SKIPPED` like `SUCCESS` for flow control.
- **Why**: GSM8K word problems rarely contain bare arithmetic expressions. Labeling "no expression found" as an error caused (a) the executor to retry the tool node, (b) the confidence engine to penalize the result, and (c) downstream LLM nodes to stall. SKIPPED correctly signals "this optional branch was not applicable."

## D12. 429 Rate-Limit Drain Instead of Circuit-Breaker Trip
- **Choice**: HTTP 429 responses drain the provider's RPM bucket to 0 (triggering immediate failover to the next provider) but do NOT count as a circuit-breaker failure.
- **Why**: Rate limiting is transient — the provider is healthy, just temporarily throttled. Tripping the circuit breaker on 429 would open it for 60 seconds, blocking all requests to a provider that simply needs a brief pause.

## D13. Security Hardening (Safe JSON Artifacts, Streaming Size Guard, Delimiter Escaping, Optional Bearer Auth)
- **Choice**: Serialize router (`LogisticRegression` / `LGBMBooster`) and confidence calibrator (`LogisticRegression` + `IsotonicRegression`) weights to JSON instead of Python `pickle`; enforce streaming byte limits and bounded per-IP tracking in pure ASGI middleware; neutralize closing XML delimiters inside untrusted retrieval/tool blocks; redact multimodal list turns, `inline_context`, API tokens, and upload OCR/STT text while scoping/skipping cache on PII/multi-turn requests; validate upload magic bytes; and enforce `NEUROROUTE_API_KEY` across `/api/*` and `/v1/*` when configured.
- **Why**: Eliminates unsafe `pickle` deserialization, chunked payload bypasses, tag-breakout prompt injections, cross-user cache leaks, and unauthenticated state mutation without adding paid services or external dependencies.

## D14. Hostile Re-Audit Controls (IDOR Ownership, Header-Based Auth, Per-IP Quotas, Header Hygiene)
- **Choice**: Enforce caller `owner_ns` scoping on SQLite receipts and SSE queues, reject guessable IDs (`< 20` chars) and silent receipt overwrites (`409 Conflict`), mint HMAC share tokens (`/api/receipts/{id}/share`), pass Google AI keys in `x-goog-api-key` headers rather than `?key=` URL query strings, extend delimiter neutralization to `self_consistency`, `verify`, and `system`/`developer` caller roles, add per-IP daily request caps (`150/day`), isolate uploads into a MIME-suffixed temp sandbox without exposing raw exception text, and attach CSP/nosniff/DENY security headers in FastAPI and Nginx.
- **Why**: Prevents cross-caller receipt enumeration, URL/exception key leakage, prompt breakout on voting/verifier branches, single-IP quota exhaustion, and client traceback leakage.

## D15. Inference Instrument-Panel Aesthetic
- **Choice**: Neutral matte-graphite surfaces (`#111214` / `#17191c`), warm off-white text (`#f0ede6`), three semantic signals (Amber `#f59e0b`, Teal `#14b8a6`, Red-Orange `#f97316`), `IBM Plex Sans` + `IBM Plex Mono` (`tabular-nums`), and an asymmetric 12-column Live Console grid putting the execution DAG above the fold.
- **Why**: Removes decorative SaaS gradients/cards and prioritizes legible operational telemetry; validated at `99/100/100/91` Lighthouse scores and zero desktop/mobile (`390px`) console/layout errors.


