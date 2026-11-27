# NeuroRoute — System Architecture

```mermaid
flowchart TD
    IN["Ingress: /v1/chat/completions or /api/route"] --> PII["PII Shield (Regex + Luhn/SSN validation)"]
    PII --> CACHE{"Semantic Cache (MiniLM cosine >= 0.95)"}
    CACHE -->|Hit| REC["RouteReceipt + Counterfactual"]
    CACHE -->|Miss| EST["Complexity Estimator (15 surface features + MiniLM + LightGBM)"]
    EST --> PLAN["Pathway Planner + LinUCB Bandit + Budget Dial"]
    PLAN --> EXEC["Async DAG Executor (parallel branches, timeouts, SSE events)"]
    EXEC --> CONF["Calibrated Confidence Engine (Platt + Isotonic)"]
    CONF --> CTRL{"VoC Controller: Stop / Escalate / Abstain"}
    CTRL -->|Escalate| PLAN
    CTRL -->|Stop or Abstain| REC
    REC --> DB["SQLite (receipts, node_runs, feedback, bandit_state)"]
```

## Components
- **KeyPool & Circuit Breakers** (`backend/providers/`): Token-bucket rate limiters (`RPM`, `RPD`, `TPM`, `TPD`) + `CLOSED`/`OPEN`/`HALF_OPEN` circuit breakers across Google AI Studio, Groq, and OpenRouter.
- **DAG Nodes** (`backend/nodes/`): `tool` (AST-whitelisted safe calculator), `retrieve` (FAISS + FastEmbed MiniLM with lexical fallback), `llm` (with `<retrieved_context>` anti-injection delimiters), `verify` (cross-family verification), and `self_consistency` (`k`-sample voting).
- **Mission Control Frontend** (`frontend/`): 6-screen React + TypeScript SPA with live React Flow DAG visualization, Arena side-by-side race, Benchmark Lab reading `/bench/results/`, Self-Optimize drift/dial view, OpenAI Gateway playground, and Disclosure/About page.
