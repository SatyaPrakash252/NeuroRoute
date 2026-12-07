# NeuroRoute — SNH'26 Submission Video Script & Web Demo Playbook

> **Target duration:** **4:15 – 4:30** *(safely inside the **5:00 max** limit on the SNH'26 submission form)*
> **6-Beat Flow (matches Deck Slide 7):** `01 Easy` -> `02 Moderate RAG (+ PII Guard)` -> `03 High-Risk T3+V` -> `04 Arena Race` -> `05 Benchmark Lab` -> `06 Self-Optimize & Gateway` -> `Prior Art & Limits`

---

## 1. How to Launch the Web Demo (2 Terminals)

Run from `d:\SNH-AI-02-NeuroRoute`:

```powershell
# Terminal 1 — FastAPI backend (warms all-MiniLM-L6-v2 + 992-chunk FAISS index on boot)
cd d:\SNH-AI-02-NeuroRoute
python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Terminal 2 — Vite + React console UI
cd d:\SNH-AI-02-NeuroRoute\frontend
npm run dev
```

Open **`http://localhost:5173`** in a **Chrome Incognito** window (`Ctrl+Shift+N`).

---

## 2. Pre-Recording Checklist (30 Seconds Before Clicking Record)

- [ ] **Window & Zoom**: Set Chrome to `1920x1080` (or maximize on a 1080p screen) at `100%` zoom.
- [ ] **Two Browser Tabs Ready**:
  - **Tab 1**: `http://localhost:5173` (`Live Console` open).
  - **Tab 2**: `deck/NeuroRoute_SNH26.pdf` opened directly to **Slide 6** (`Pareto + Prior Art`).
- [ ] **Hide Sensitive Windows**: Close `.env`, IDE terminals containing logs, and browser bookmarks bar; enable **Windows Do Not Disturb**.
- [ ] **Keep `Presenter` OFF**: Leave the top-right `Presenter` button **unselected** on Tab 1 so quick demo buttons (`Division (T1)`, `VCU Multi-Hop (T2)`, `Opioid Triage (T3/V)`, `PII Redaction Check`) stay visible.
- [ ] **Check API / Replay Fallback**: Click `Division (T1)` once before recording to confirm `all-MiniLM-L6-v2` is warm. If free-tier APIs hit `429` or slow down (`> 5 s`), click **`Replay Stored`** to turn **`REPLAY: ON`** (live `Replay: stored real runs` badge—never hide it, highlight it as resilience).
- [ ] **Audio Check**: Record a 5-second test clip first to verify crisp voice audio without clipping.
- [ ] **Hotkeys**: Remember **`1`–`6`** switches tabs instantly: `1` Console · `2` Arena · `3` Benchmark Lab · `4` Self-Optimize · `5` Gateway · `6` About.

---

## 3. Exact Spoken Script & Screen Choreography

*(Read at a relaxed ~130 words/min pace. Spoken lines are inside blockquotes; on-screen clicks and mouse pointers are in bold.)*

### `0:00 – 0:25` · Hook (Start directly on Tab `1 · Live Console`)

- **On Screen**: `http://localhost:5173` (`Live Console`) clean and uncrowded. Briefly sweep mouse across the top navigation tabs (`Live Console`, `Arena`, `Benchmark Lab`, `Self-Optimize`, `Gateway`).
- **Say**:
  > "Hi, I'm Satyaprakash Rout, presenting **NeuroRoute** for SpectoV National Hackathon problem **SNH-AI-02**. Production AI apps burn the exact same latency and token budget on 'What is 144 divided by 12?' as on an emergency medical triage prompt. NeuroRoute replaces that fixed pipeline with a self-optimizing inference router: in **6.2 milliseconds** median overhead on CPU, it inspects the prompt, plans a typed execution DAG from **T0 to T4**, calibrates confidence across **7 normalized signals**, escalates or abstains when safety demands it, and adapts online with a contextual **LinUCB bandit**."

---

### `0:25 – 1:55` · Live Console: Easy -> PII Guard -> Moderate RAG -> High-Risk Verification

#### Beat `01` (`0:25 – 0:45`) — Easy Arithmetic (`Division (T1)`)
- **Click**: Under **Quick Benchmark Scenarios**, click **`Division (T1)`** (`"What is 144 divided by 12?"`).
- **Point Mouse**: **Execution Pathway DAG** (`tool -> llm [T1]`), signals badges (`diff=`, `p_tool=`), **Calibrated Confidence**, and the **Route Receipt** bar (`Shadow Cost (list prices)`, `Latency`, `Tokens`).
- **Say**:
  > "Watch four real pathways run end to end. First, a simple query: *What is 144 divided by 12?* Our 399-dimensional MiniLM plus Logistic Regression estimator spots tool eligibility immediately and routes to a lightweight AST calculator tool plus a small `T1` model instead of a slow frontier model. Every node execution, token count, latency, and shadow list cost is logged in an owner-scoped Route Receipt below."

#### Bonus Security Beat (`0:45 – 1:05`) — Pre-API PII Shield (`PII Redaction Check`)
- **Click**: With **Support Helpdesk** selected, click **`PII Redaction Check`** (`"My account email is alice@example.com and phone is (555) 234-5678..."`).
- **Point Mouse**: Briefly highlight the **`pii_redacted:2`** flag chip in the **Route Receipt** header.
- **Say**:
  > "Second, privacy: before any prompt leaves to a third-party free-tier API or enters the semantic cache, NeuroRoute's regex and Luhn PII Shield strips emails, phones, cards, Aadhaar IDs, and API tokens locally—recorded cleanly as `pii_redacted:2` on the receipt."

#### Beat `02` (`1:05 – 1:25`) — Moderate Multi-Hop RAG (`VCU Multi-Hop (T2)`)
- **Click**: Under **Quick Benchmark Scenarios**, click **`VCU Multi-Hop (T2)`**.
- **Point Mouse**: **`p_rag`** signal pill, **`RETRIEVE -> LLM`** nodes in the DAG, and the **Calibrated Confidence** panel (`raw=...`, signal grid).
- **Say**:
  > "Third, a multi-hop HotpotQA question triggers our local CPU FAISS index—`all-MiniLM-L6-v2` over 992 passages wrapped in XML anti-injection delimiters. Uncorroborated single-model drafts have raw confidence capped at `0.84` prior to Platt plus Isotonic calibration so unverified answers cannot claim 99% certainty."

#### Beat `03` (`1:25 – 1:55`) — High-Risk Safety Verification (`Opioid Triage (T3/V)`)
- **Click**: Under **Quick Benchmark Scenarios**, click **`Opioid Triage (T3/V)`** (`"My friend stopped breathing and has pinpoint pupils..."`).
- **Point Mouse**: **`LLM [T3] -> VERIFY [V]`** graph, **`99%`** Calibrated Confidence bar, **VoC Controller & Event Log**, and the **Route Receipt** node table (`llm_t3`, `ver_1`, `Shadow $`).
- **Say**:
  > "Finally, contrast that with clinical triage: suspected opioid overdose. NeuroRoute forces high-risk routing through `T3` plus a **cross-family Verifier** from a separate model vendor family so one model never audits itself. If confidence falls below the risk threshold, the Value-of-Computation controller escalates or safely abstains instead of guessing."

---

### `1:55 – 2:35` · Beat `04`: Side-by-Side Arena Race (Press Key `2`)

- **Action**: Press **`2`** to switch to **Arena** *(notice the moderate VCU Multi-Hop query is already pre-loaded by default)*. Click **`Run Race`**.
- **Point Mouse**: **Shadow Cost Race (list prices)** bar (`NeuroRoute` vs `Fixed B3 Pipeline`), **Latency Race** bar, percentage deltas, both answers side by side, and the bottom disclaimer (**`Single-query race. Benchmark Lab has the N=30 evidence.`**).
- **Say**:
  > "In the **Arena**, we race NeuroRoute directly against Fixed Pipeline **B3**—running `T3_large_verify` blindly on every request. Both pipelines execute in parallel on the exact same prompt, letting you verify live shadow list-price savings and latency speedups—including automatic `B6` vs `B3` Replay fallback if free-tier providers rate-limit. And as noted at the bottom, Arena is a single query; statistical proof lives in Benchmark Lab."

---

### `2:35 – 3:25` · Beat `05`: Benchmark Lab Pareto & Calibration (Press Key `3`)

- **Action**: Press **`3`** to open **Benchmark Lab**.
  1. Sweep over the teal **`HEADLINE (N=30 matched test queries, commit 6b2c8a5)`** banner.
  2. Hover across **`B6` (amber)** vs **`B3` (orange-red)** on the **Pareto Frontier** scatter plot and **Median p50 Latency** chart *(point briefly that `Plot N<=10 Smoke Runs` is unchecked by default)*.
  3. Scroll slightly to **`Per-Category Accuracy (B6)`** and **`Calibration Reliability Diagram`** (`ECE = 0.1275`).
- **Say**:
  > "Every metric in Benchmark Lab is loaded directly from committed JSON files at git commit **`6b2c8a5`**, with small `N<=10` validation smoke tests hidden by default. Across 30 leakage-free test queries spanning GSM8K, ARC-Challenge, HotpotQA, TriviaQA, and high-risk safety prompts, **NeuroRoute + Bandit (`B6`) matches Fixed Pipeline `B3` at 86.67% accuracy** (`26/30`), while cutting **shadow list cost by 43.5%** (`95% CI [26.8%, 65.8%]`), cutting **median latency by 51.4%** (`1585.5 ms` vs `3265 ms`), and dropping provider errors from **4 to 1**. Judges can click Analyze on any run row to audit category accuracy and calibration curves live."

---

### `3:25 – 3:55` · Beat `06`: Self-Optimize Bandit & OpenAI Gateway (Keys `4` and `5`)

- **Action (`3:25 – 3:40`)**: Press **`4`** (**Self-Optimize**). Drag **`Live Policy / Budget Dial`** briefly (`0.50` -> `0.75`), point to **`LinUCB Bandit State (DisjointLinUCB, alpha=0.8)`** arms table, and highlight **`Run Live Drift Stream`**. *(Wait: only click `Run Live Drift Stream` if you have extra time and keys are fast; otherwise narrate it clearly without stalling for 6 serial API calls!)*
- **Action (`3:40 – 3:55`)**: Press **`5`** (**Gateway**). Point to the **`Python OpenAI SDK Client`** card (`window.location.origin/v1`, `model="neuroroute-auto"`), optionally click **`Send`** once if fast, and highlight **`Provider Key Pool & Circuit Breakers`** (`google_ai`, `groq`, `openrouter`).
- **Say**:
  > "In **Self-Optimize**, teams adjust the cost-versus-verification dial while our Disjoint LinUCB bandit updates template selection from observed reward outside high-risk gates. And dropping NeuroRoute into an existing Python OpenAI app requires changing just two lines—`base_url` and `model="neuroroute-auto"`—exposing `X-NeuroRoute-*` telemetry headers and per-provider circuit breakers."

---

### `3:55 – 4:25` · Prior Art, Honest Limits & Close (Tab `2` Slide 6 -> Key `6 About`)

- **Action (`3:55 – 4:10`)**: Switch to Chrome **Tab 2** (`NeuroRoute_SNH26.pdf`, **Slide 6**) and trace the bottom **PRIOR ART** box.
- **Action (`4:10 – 4:25`)**: Switch back to **Tab 1** and press **`6`** (**About**), scrolling gently over **Model, API & Dataset Disclosure** and **Honest Limitations**.
- **Say**:
  > "Unlike single-model routers such as RouteLLM, Not Diamond, OpenRouter Auto, or LiteLLM, NeuroRoute plans the full execution DAG—retrieval, AST math, cross-family verification, confidence calibration, VoC escalation or abstention, and online LinUCB adaptation. Just as importantly, we state our limits upfront: `N=30` creates overlapping confidence intervals; Always-Small `B1` remains tough to beat on easy prompts; `B6` test calibration ECE is `0.128` vs `0.064` for `B5`; all dollar costs are public list-price shadow estimates on `$0` free tiers; and upload OCR/STT runs via `/api/upload` rather than an in-DAG vision node. Verified by 83 pytest tests at 91% core coverage on GitHub—thank you."

---

## 4. Quick Recovery Rules During Recording

- **If an upstream provider returns `429` or stalls**: Turn **`REPLAY: ON`** in Live Console—do not pause or restart from scratch unless the screen looks messy; `Arena` already falls back automatically to matching `B6` vs `B3` runs with a clear `Replay: stored real runs` banner.
- **If you stumble on a sentence**: Pause quietly for 2 full seconds while keeping the mouse still, then repeat only that sentence—it takes 10 seconds to trim the pause cleanly in Clipchamp.
- **Total length check**: Keep the raw clip **under `4:45`** so YouTube upload matches the form's **`max 5min`** rule cleanly.
