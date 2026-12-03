# NeuroRoute — 3-Minute Demo Script

1. **Hook (0:00–0:15)**: "Every AI app burns the exact same compute on 'hi' as on a medical triage question. NeuroRoute designs its own computational pathway per input."
2. **Live Console (0:15–1:05)**: Click **Try 4 Demo Queries** (or run them one by one):
   - Easy greeting → `T1_small`, sub-second, tiny shadow cost.
   - Arithmetic query → `T0_cache_tool` / safe calculator verification.
   - Multi-hop query → `T2_rag_medium` (`retrieve ∥ llm` parallel DAG).
   - High-risk chest pain query → `T3/T4` with cross-family verification, live escalation if confidence is low, calibrated confidence gauge, and Route Receipt counterfactual.
3. **Arena (1:05–1:35)**: Run the same query side by side against the Fixed Max Pipeline — show live cost and latency race bars.
4. **Benchmark Lab (1:35–2:05)**: Show the Pareto frontier chart and table loaded from real `/bench/results/*.json` files.
5. **Self-Optimize (2:05–2:30)**: Slide the Budget Dial and run the Live Drift Stream to show LinUCB adapting across traffic shifts.
6. **Gateway & Close (2:30–3:00)**: Show the 3-line OpenAI SDK base-URL swap in Gateway, then close honestly with `LIMITATIONS.md`.
