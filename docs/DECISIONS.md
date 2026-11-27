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

