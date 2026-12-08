# NeuroRoute SNH'26 Deck — Verified Number & Source Provenance (`SOURCES.md`)

Every metric, token count, latency, dollar figure, dataset count, model ID, commit count, and hardware spec in `NeuroRoute_SNH26.pdf` / `NeuroRoute_SNH26.pptx` traces directly to the files or commands listed below.

## S1 — Title & Basic Information

- **Author / Track / ID / Title**: Prompt specification (`Satyaprakash Rout`, `AI`, `SNH-AI-02`, `NeuroRoute: Self-Optimizing AI Inference Architecture`) + `README.md`.
- **Routing Overhead (`6.2 ms` median / `13.49 ms` p95)**: `README.md` (`6.18 ms` median, `13.49 ms` p95, `0.39%` of B6 latency).
- **Hero Screenshot (Opioid Triage)**: [`docs/screens/after_console.png`](../docs/screens/after_console.png) captured from the running Live Console executing `hr_med_05` (`T3_large_verify`, `6250 ms`, `$0.00482` shadow list cost, `99%` confidence; `escalations=2` recorded in `B6_test.json`).

## S2 — Problem & Context

- **Easy Receipt (`#42`)**: `neuroroute.db` row `rowid=42`, `request_id=719b7a965cba4f3b` (`"Say hi"`): `template_id=T1_small`, `latency_ms=922.0`, `tokens_in=62`, `tokens_out=9`, `shadow_cost=0.00001` (`node_runs` exact: `$7.35e-06`), `confidence_final=0.8333` (`83%`).
- **High-Risk Receipt (`#38`)**: `neuroroute.db` row `rowid=38`, `request_id=26e89019f2ee4adb` (`"I have sudden crushing chest pain..."`): `template_id=T3_large_verify`, `latency_ms=2656.0`, `tokens_in=524`, `tokens_out=392`, `shadow_cost=0.00239` (`239x` vs `$0.00001`), `confidence_final=0.99`.
- **Fixed B3 Reference (`$4.20/1k`, `3265 ms` p50)**: `bench/results/20261127_190408_6b2c8a5_B3_test.json` summary (`shadow_cost_per_1k=4.2033`, `p50_latency_ms=3265.0`).

## S3 — Solution Architecture & Three Real Pathways

- **Pipeline Stages**: Verified in `backend/api/main.py`, `backend/core/pii.py`, `backend/core/cache.py` (`similarity_threshold=0.95`), `backend/core/estimator.py`, `backend/core/planner.py`, `backend/core/executor.py`, `backend/core/confidence.py` (7 runtime signals normalized dynamically by active weight sum; unverified raw cap `0.84`), `backend/core/controller.py`, `backend/core/bandit.py` (`compute_reward` weights `0.60/0.25/0.15`), and `backend/db/repository.py`.
- **Example Pathways**: `neuroroute.db` receipts `#42` (`922 ms`, `$0.00001`, `83%`), `#30` `ui_mx65igh0` (`7453 ms`, `$0.00280`, `99%`), and `#38` (`2656 ms`, `$0.00239`, `99%`).

## S4 — Built During Hackathon & Tech Stack

- **Modules Built**: Observed directory listing of `backend/core/`, `backend/nodes/`, `backend/api/`, `frontend/src/`, `bench/`, plus `render.yaml` / `netlify.toml` deployment config.
- **Test Metrics (`88 pytest`, `91.09%` core coverage, `2 vitest`)**: Measured after all code/test updates (`python -m pytest tests/ --cov=backend/core --cov-fail-under=80` and `cd frontend && npm run test`).
- **Git Commit Activity (`39` commits Dec 1–6; dynamic total repo count at deck build time)**: `git log --format="%ad" --date=short` (`2026-12-01`: 2, `2026-12-02`: 3, `2026-12-03`: 0, `2026-12-04`: 3, `2026-12-05`: 16, `2026-12-06`: 15; plus Nov 27 baseline and Dec 7–8 deployment polish).
- **Third-Party Libraries & Free APIs**: `pyproject.toml`, `backend/requirements-prod.txt`, `frontend/package.json`, `docs/DISCLOSURE.md`.

## S5 — AI Approach & Components

- **Feature Vector (`399-d`)**: `bench/artifacts/router_model.json` (`n_features_in=399`: `15` handcrafted + `384` MiniLM) and `backend/core/estimator.py`.
- **Corpus (`992` passages) & `top_k=3`**: `bench/datasets/rag_corpus.json` (`len=992`) and `backend/nodes/retrieve.py` line 130.
- **LinUCB (`alpha=0.8`, `7-dim`)**: `backend/core/bandit.py` lines 24–48.
- **Platt + Isotonic & `0.84` Cap**: `backend/core/confidence.py` lines 112 & 118–140.
- **Cross-Family Verification & Upload-Only OCR/STT**: `backend/nodes/verify.py`, `backend/api/routes/upload.py` (`RapidOCR`, `whisper-large-v3`), `backend/core/types.py` (`VISION_LLM` marked unimplemented).

## S6 — Impact Pareto Chart, Caveats & Prior Art

All `N = 30` matched test metrics (`git_commit = 6b2c8a5`, bootstrap `B = 10,000, seed = 42`) read programmatically by `deck/assets.py` & documented in `bench/reports/SUMMARY.md`:

| System | Source File (`bench/results/`) | Accuracy (95% CI) | Shadow $/1k (list) | p50 ms | p95 ms | ECE | Errors |
|---|---|---|---|---:|---:|---:|---:|
| B1 Always-Small | `20261127_190408_6b2c8a5_B1_test.json` | 83.33% (`70.0%–96.7%`) | `$0.0717` | 742.5 | 1719.0 | — | 0 |
| B2 Always-Large | `20261127_190408_6b2c8a5_B2_test.json` | 83.33% (`70.0%–96.7%`) | `$3.2973` | 867.0 | 5094.0 | — | 0 |
| B3 Fixed Pipeline | `20261127_190408_6b2c8a5_B3_test.json` | 86.67% (`73.3%–96.7%`) | `$4.2033` | 3265.0 | 9922.0 | `0.1250` | 4 |
| B4 Static Rules | `20261127_190408_6b2c8a5_B4_test.json` | 83.33% (`70.0%–96.7%`) | `$0.9947` | 711.0 | 6969.0 | `0.1800` | 3 |
| B5 NeuroRoute | `20261127_190408_6b2c8a5_B5_test.json` | 80.00% (`63.3%–93.3%`) | `$1.0976` | 851.0 | 6032.0 | `0.0643` | 0 |
| B6 NeuroRoute+Bandit | `20261127_190408_6b2c8a5_B6_test.json` | 86.67% (`73.3%–96.7%`) | `$2.3738` | 1585.5 | 6172.0 | `0.1275` | 1 |

- **Headline Deltas (`B6` vs `B3`)**: `python bench/scripts/generate_reports.py --results-dir bench/results --output-dir bench/reports` -> paired accuracy delta `+0.00 pp` (`0/30` query-level difference), `-43.5%` shadow cost (`CI [26.8%, 65.8%]`), `-51.4%` p50 latency (`CI [19.6%, 81.0%]`), `1 vs 4` errors.
- **Prior Art Summary**: `README.md` Prior Art table.

## S7 — Demo Flow (3 Large Screenshots + 6-Beat Order)

- Beat sequence matches the 6 live product beats: `01 Easy` -> `02 Moderate RAG` -> `03 High-Risk T3+V` -> `04 Arena Race` -> `05 Benchmark Lab` -> `06 Self-Optimize`.
- Beat 1 (`s7_1_easy.png`): Live Console Replay of `faq_08` (`B6_test.json`, `T1_small`, `1828 ms`, `$0.000009`, `83%`).
- Beat 3 (`docs/screens/after_console.png`): Verified capture (`hr_med_05`, `T3_large_verify`, `6250 ms`, `$0.00482`, `99%`).
- Beat 4 (`s7_4_arena.png`): Executed Arena race on `Division (T1)` (`-97.8%` cost delta, `-43.1%` latency delta).

## S8 — AI Checklist 1/3

- **Tiers & Shadow Prices (`$/1M`)**: `backend/tiers.yaml` & `backend/pricing.yaml`. *(Note table abbreviations map to exact IDs: `google/gemma-4-31b-it:free`, `nvidia/nemotron-3-ultra-550b-a55b:free`, `google/gemma-4-26b-a4b-it:free`.)*
- **Dataset Splits & Licences**: `bench/datasets/splits/{train,val,test}.jsonl` (`280/140/140` verified line counts + `docs/DISCLOSURE.md` licences).
- **Router Training Details**: `bench/artifacts/msp_labels.json` (`30` train records), `bench/artifacts/router_model.json` (`LogisticRegression`, `399` features). Fitting `ComplexityEstimator.fit(...)` in an isolated temp script yielded `train_accuracy = 0.90`, `cv_accuracy = 0.90`, warm fit time **`11.6784 s`** (`14.5351 s` incl. cold FastEmbed init). *(Prior online MSP API oracle trial wall time was not logged during Nov 27 generation.)*
- **Calibrator Fit Timing**: `bench/artifacts/calibrator.json` (`val ECE = 0.0017`), `ConfidenceEngine.fit_calibrator` (`N=140`) measured at **`0.0489 s`** in isolated temp run.
- **Dev Hardware**: `Get-CimInstance Win32_Processor / Win32_ComputerSystem / Win32_VideoController` (`12th Gen Intel(R) Core(TM) i5-12500H`, `16` logical processors, `16,781,885,440` bytes = `15.6 GiB` / `16 GB` RAM, `Intel(R) Iris(R) Xe Graphics` only, no discrete GPU). Production runtime RSS measured locally at `145.6 MB` post-warmup / `154.1 MB` peak (`WS=154.0 MB`, `Priv=153.8 MB`) targeting Render `512 MB` Free tier.

## S9 — AI Checklist 2/3

- **3 Receipt Token Scenarios (`neuroroute.db`)**:
  - Easy (`#42`, `719b7a965cba4f3b`): `62` in / `9` out (`71` total), `1` node (`llm_t1`), `$0.00001`, `922 ms`, `83.3%`.
  - Moderate+Esc (`#30`, `ui_mx65igh0`): `4434` in / `682` out (`5116` total), `8` node runs, `$0.00280`, `7453 ms`, `99.0%`.
  - High-Risk (`#38`, `26e89019f2ee4adb`): `524` in / `392` out (`916` total), `2` nodes (`llm_t3 -> ver_1`), `$0.00239`, `2656 ms`, `99.0%`.
- **End-to-End `p50` / `p95` Chart**: Generated directly from `bench/results/20261127_190408_6b2c8a5_B*_test.json` (`latency_p50_p95.png`).

## S10 — AI Checklist 3/3

- **Vector DB**: `backend/nodes/retrieve.py`, `bench/artifacts/rag_vectors.npy` shape `(992, 384)` `float32`, `bench/datasets/rag_corpus.json` (`992` passages, word count min `12` / median `81.0` / max `1309`), `top_k = 3`.
- **Confidence / VoC / Bandit / Upload**: `backend/core/{confidence,controller,bandit}.py` (7 signals using raw weights `0.38, 0.25, 0.20, 0.15, 0.14, 0.12, 0.03` summing to `1.27`, divided dynamically by the active weight sum), `backend/api/routes/upload.py` (`<= 5 MB` cap, MIME + magic bytes, `RapidOCR`, Groq `whisper-large-v3`, `PIIShield`).

## S11 — Closing Links & Honest Limitations

- **QR Codes (`deck/assets/qr_repo.png`, `deck/assets/qr_live_demo.png`)**: Generated from `https://github.com/SatyaPrakash252/NeuroRoute` and `https://neuroroute-snh26.netlify.app` (or `NEUROROUTE_DEMO_VIDEO_URL` if set).
- **Honest Limits**: `docs/LIMITATIONS.md` items 1–8.
