# NeuroRoute — 3-Minute Demo Video Script

> Target runtime: **2:55 – 3:05**. Keep narration crisp, factual, and free of filler adjectives.

## Pre-Recording Checklist (Complete Before Clicking Record)

- [ ] **Resolution**: 1920x1080 (1080p) display or Chrome window locked at `1440x900` / `1920x1080`, 100% zoom.
- [ ] **Clean browser profile**: Incognito or dedicated guest Chrome profile (no bookmarks bar clutter, no extensions popping up).
- [ ] **No notifications / secrets**: Enable Windows Focus Assist / Do Not Disturb; **close `.env`, IDE terminal logs, and API key tabs** before screen capture.
- [ ] **Servers warm**: Start backend (`uvicorn backend.api.main:app --port 8000`) and frontend (`npm run dev`), wait for initial `/health` warm-up so MiniLM + FAISS are loaded.
- [ ] **Backup ready**: Verify `Replay Stored` toggle works offline in case free-tier provider RPM throttles mid-take.
- [ ] **Audio check**: Record a 5-second test clip first to verify mic level without clipping.
- [ ] **Slide ready**: Have the Prior Art comparison table (`README.md` or 1 local slide) ready in a second tab for `2:05`.

---

## Shot-by-Shot Script & Exact Timings

### `0:00 – 0:15` · Hook (Live Console Open on Screen)
- **Visual**: Browser opens directly on `Live Console` (`http://localhost:5173`), no landing page.
- **Narration**: *"Production LLM apps burn the exact same latency and token budget on '144 divided by 12' as on an emergency medical triage question. NeuroRoute designs its own execution DAG per prompt in six milliseconds."*

### `0:15 – 1:15` · Live Console: Easy -> Moderate -> High-Risk + Confidence & Escalation
- **0:15 – 0:30 (Easy)**: Click **`Division (T1)`** (`What is 144 divided by 12?`) -> click **`Route Request`** (or let auto-run).
  - **Point mouse to**: Right DAG (`tool_1 -> llm_t1`), bottom summary (`latency_ms`, `shadow_cost`), confidence `83%`.
  - **Narration**: *"Easy arithmetic runs the AST tool node plus a small T1 model, completing in ~1.3s for fractions of a tenth of a cent in shadow list cost."*
- **0:30 – 0:50 (Moderate RAG)**: Click **`VCU Multi-Hop (T2)`** under `Quick Benchmark Scenarios`.
  - **Point mouse to**: Signals strip (`diff`, `p_rag`, `p_tool`), DAG (`retrieve -> llm`), and calibrated confidence gauge.
  - **Narration**: *"Multi-hop factual prompts trigger retrieval grounding, capping unverified single-model confidence cleanly while wrapping retrieved text in anti-injection tags."*
- **0:50 – 1:15 (High-Risk Medical Verification & Receipt)**: Under **`Public Triage`**, click **`Opioid Triage (T3/V)`** (`My friend stopped breathing...`).
  - **Point mouse to**: `LLM [T3] -> VERIFY [V]` cross-family DAG, **`99%`** Calibrated Confidence bar, `VoC Controller` / escalation trace (if triggered live), and scroll slightly to **`Route Receipt`** counterfactual & node table.
  - **Narration**: *"Medical safety routes to T3 plus a cross-family Verifier from a different model family. If confidence drops below threshold, the VoC controller escalates or abstains rather than guessing."*

### `1:15 – 1:45` · Arena Side-by-Side Race
- **Action**: Press keyboard shortcut **`2`** (or click **`Arena`** tab).
- **Action**: Click **`Division (T1)`** preset -> click **`Run Race`**. Wait for both lanes to finish.
- **Point mouse to**: **Shadow Cost Race** bar (NeuroRoute amber vs Fixed B3 red-orange) and **Latency Race** bar (teal vs red-orange), plus `delta %`.
- **Narration**: *"In the Arena, we race NeuroRoute against Fixed Pipeline B3 on the exact same prompt. NeuroRoute picks a lightweight DAG while B3 forces T3 plus cross-family verification—showing live cost and latency savings side by side."*

### `1:45 – 2:15` · Benchmark Lab Pareto Chart & Real Headline Numbers
- **Action**: Press keyboard shortcut **`3`** (or click **`Benchmark Lab`** tab).
- **Point mouse to**: Green/teal **`HEADLINE`** banner at top -> **`Pareto Frontier`** scatter plot (`B6` amber top-left of `B3` red-orange) -> raw JSON table (`Commit 6b2c8a5`, clickable **`Analyze`** per-category & calibration curve).
- **Narration**: *"Every number here comes from real stored runs at commit `6b2c8a5`. Across 30 leakage-free test queries, NeuroRoute plus LinUCB Bandit (`B6`) matches Fixed Pipeline `B3` at 86.67% accuracy while cutting shadow list cost by 43.5% and median latency by 51.4%—with 1 error instead of 4."*

### `2:15 – 2:35` · Prior Art Slide (`README.md` Prior Art Table)
- **Action**: Switch to tab/slide showing the **Prior Art vs. NeuroRoute** table.
- **Narration**: *"Tools like RouteLLM, Not Diamond, OpenRouter Auto, and LiteLLM choose which model responds. NeuroRoute plans the whole pathway—retrieval, AST calculator tools, cross-family verification, confidence calibration, escalation or abstention, and online LinUCB adaptation."*

### `2:35 – 3:00` · Honest Limitations & Close (`About` Tab / Final Frame)
- **Action**: Switch back to app -> press **`6`** (**`About`** tab, scrolling briefly to `Honest Limitations`) or click **`Gateway` (`5`)** showing 3-line OpenAI SDK swap.
- **Narration**: *"We report weaknesses transparently: `N=30` yields overlapping confidence intervals, `B1` Always-Small stays very competitive on easy prompts, and `B6` test calibration ECE is 0.128 vs 0.064 for B5. Still, everything runs on a $0 free-tier key pool with Replay fallback and an OpenAI-compatible `/v1` drop-in endpoint. Thanks—code and raw results are in the repo."*
