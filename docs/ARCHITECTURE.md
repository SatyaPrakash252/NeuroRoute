# NeuroRoute — System Architecture

```mermaid
flowchart TD
    IN["Ingress: /v1/chat/completions or /api/route"] --> MW["ASGI RateLimit, Daily Quota, Size Guard & SecurityHeaders"]
    MW --> AUTH["Optional Bearer/X-API-Key + Caller Ownership Namespace"]
    AUTH --> PII["PII Shield (Regex + Luhn/SSN) + XML Delimiter Sanitizer"]
    PII --> CACHE{"Semantic Cache (MiniLM cosine >= 0.95, caller-isolated)"}
    CACHE -->|Hit| REC["RouteReceipt (144-bit unguessable ID + owner_ns)"]
    CACHE -->|Miss| EST["Complexity Estimator (15 surface features + MiniLM + LR/LGBM)"]
    EST --> PLAN["Pathway Planner (T0-T4) + LinUCB Bandit + Policy Dial"]
    PLAN --> EXEC["Async DAG Executor (parallel branches, timeouts, SSE)"]
    EXEC --> CONF["Calibrated Confidence Engine (Platt + Isotonic)"]
    CONF --> CTRL{"VoC Controller: Stop / Escalate / Abstain"}
    CTRL -->|Escalate| PLAN
    CTRL -->|Stop or Abstain| REC
    REC --> DB["SQLite (owner-scoped receipts, node_runs, feedback, bandit_state)"]
```

## Components

- **Ingress & Hardening (`backend/api/`)**: `RateLimitAndSizeMiddleware` enforces per-IP RPM, streaming body byte caps (`256 KB` JSON / `10 MB` upload), and global + per-IP daily quotas (`500` global / `150` per-IP default). `SecurityHeadersMiddleware` injects `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and strict API CSP. `deps.py` enforces optional `NEUROROUTE_API_KEY` authentication, 144-bit `request_id` generation, caller ownership isolation (`owner_ns`), and HMAC share tokens.
- **KeyPool & Circuit Breakers (`backend/providers/`)**: Token-bucket rate limiters (`RPM`, `RPD`, `TPM`, `TPD`) + `CLOSED`/`OPEN`/`HALF_OPEN` circuit breakers across Google AI Studio (`x-goog-api-key` header auth), Groq, and OpenRouter, with sanitized error reporting (`sanitize_error_message`).
- **DAG Nodes (`backend/nodes/`)**: `tool` (AST-whitelisted safe calculator), `retrieve` (FAISS + FastEmbed MiniLM with lexical fallback), `llm` (`system`/`developer` role strip + `<retrieved_context>` delimiter escaping), `verify` (cross-family verification inside `<candidate_answer>` tags), and `self_consistency` (`k`-sample voting with delimiter sanitization).
- **Replay & Persistence (`backend/core/replay.py`, `backend/db/`)**: Reconstructs stored benchmark runs (`flags=['replayed']`) cleanly when offline or rate-limited; parameterized async SQLite persistence prevents receipt overwrite and cross-caller enumeration.
- **Instrument-Panel Frontend (`frontend/`)**: 6-screen React + TypeScript UI (`Live Console`, `Arena`, `Benchmark Lab`, `Self-Optimize`, `Gateway`, `About`) in a matte-graphite + amber/teal/red-orange design system with `IBM Plex Sans` + `IBM Plex Mono`, Nginx `/api`, `/v1`, `/health` reverse proxy, and defensive browser headers.
