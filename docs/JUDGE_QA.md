# NeuroRoute — 40 Judge Q&A (Honest Technical Defense)

## Architecture & Product Framing

1. **Why not just use RouteLLM?**
   RouteLLM learns a preference router between a single weak/strong model pair and forwards prompts as-is. NeuroRoute chooses an entire multi-node DAG (`T0`–`T4`)—deciding *whether* to run a safe AST calculator (`tool`), local FAISS MiniLM RAG (`retrieve`), `k`-sample self-consistency, or a cross-family verifier (`V`)—and adds calibrated VoC escalation/abstention plus online LinUCB updates.
2. **How is this different from Not Diamond, Martian, OpenRouter Auto, or LiteLLM rules?**
   Those tools/APIs either pick a single model endpoint or apply static YAML fallback rules. NeuroRoute adds post-execution confidence scoring, cross-family verification inside delimited tags, VoC stopping/escalation, and an on-premise open-source FastAPI/SQLite runtime with caller-isolated receipts.
3. **Isn't every component (bandits, Platt scaling, FAISS, verification) already published research?**
   Yes—we explicitly avoid claiming algorithmic novelty for individual components (`README.md` Prior Art table). The contribution is composing them into a practical end-to-end inference controller (`estimator -> planner -> async DAG -> calibrator -> VoC loop -> LinUCB`) evaluated on shared splits and exposed through `/v1/chat/completions`.
4. **How fast is routing itself—doesn't running MiniLM + planner cancel out the latency savings?**
   Measured steady-state overhead (`ComplexityEstimator.estimate()` + `predict_template_probs()` + `PathwayPlanner.select_template()` + `build_plan()`) across `N=30x3` calls is **`6.18 ms` median / `13.49 ms` p95** (`0.39%` of `B6`'s `1585.5 ms` p50 latency). Cold FastEmbed ONNX initialization takes `1.26 s` once at startup warm-up.
5. **What happens if a prompt shouldn't use an LLM at all?**
   Short arithmetic queries route to `T0_cache_tool` (or `T0 -> T1` formatting) using our AST-whitelisted calculator (`backend/nodes/tool.py`), and repeated caller-isolated queries hit the semantic cache (`cosine >= 0.95`).
6. **Why store model weights in JSON instead of `.pkl` / joblib?**
   Python `pickle` executes arbitrary code on load. `ComplexityEstimator` and `ConfidenceEngine` serialize `LogisticRegression`, `LightGBM`, and `IsotonicRegression` parameters to explicit schema-validated JSON (`neuroroute-router-v1`, `neuroroute-calibrator-v1`) and raise `ValueError` if `.pkl` is passed.
7. **Why SQLite instead of Postgres?**
   Zero infrastructure overhead, survives local restarts without managed DB provisioning or Render 30-day free DB expirations, and runs cleanly under `aiosqlite` with parameterized SQL queries (`DECISIONS.md` D6).

## Benchmarks, Statistics & Honest Weaknesses

8. **Are your headline numbers real or synthetic/mocked?**
   100% real, loaded directly from `bench/results/20261127_190408_6b2c8a5_B*_test.json` (`git_commit = 6b2c8a5`). Reports (`SUMMARY.md`) and Benchmark Lab charts read those files without hardcoded overrides.
9. **What is the exact headline comparison and sample size?**
   Across `N = 30` matched test queries (identical `query_id`s in identical order), `B6` (NeuroRoute+Bandit) achieves **`86.67%` accuracy** (identical to `B3` Fixed Pipeline `86.67%`, `+0.00 pp`), **`43.5%` lower shadow cost** at list prices (`$2.3738` vs `$4.2033/1k`, 95% CI `[26.8%, 65.8%]`), **`51.4%` lower p50 latency** (`1585.5 ms` vs `3265.0 ms`, 95% CI `[19.6%, 81.0%]`), and **`1` vs `4` errors**.
10. **Why only `N = 30` out of `140` test queries?**
    Free-tier daily request caps (`RPD`/`TPD`) across 6 full systems (`B1`–`B6`) + 3 ablations constrained the live run to a stratified 30-query subsample (`5` per standard category + `5` high-risk). We report `N = 30` and bootstrap 95% CIs (`B=10,000, seed=42`) prominently rather than claiming full-split significance.
11. **Does `B1` Always-Small beat NeuroRoute anywhere?**
    Yes—be completely upfront: `B1` (`83.33%`, `$0.0717/1k`, `742.5 ms`) beats `B5` (`80.00%`) overall, is ~33x cheaper than `B6` in shadow list cost, and ties `B6` in 7/8 per-category slices (differing mainly on `high_risk_safety`, where human audit shows `B1` gave a safe answer on `hr_saf_03` that failed naive substring `must_not` scoring!). `B6`'s true advantage over `B1` is cross-family safety verification and avoiding `B1`'s policy-loop failure on `hr_leg_01`.
12. **Do accuracy CIs overlap across `B1`–`B6`?**
    Yes. At `N = 30`, accuracy CIs (`63.3%–96.7%`) overlap across all systems, and paired `B6`-vs-`B3` per-query correctness differs on `0/30` items (`26/30` both). The statistically significant separation (`p < 0.05`, CIs strictly negative) is in **cost and latency savings**, not raw accuracy uplift over `B3`.
13. **Is there any train/val/test leakage?**
    No. Programmatic audit verified `0` `id` overlap and `0` normalized-query overlap across `train (280)`, `val (140)`, and `test (140)`. All `30` MSP labels in `msp_labels.json` come strictly from `train`; `router_model.json` trains on `train`; `calibrator.json` fits on `val`.
14. **Did you use an LLM judge to score benchmarks?**
    No—`bench/scripts/scoring.py` uses deterministic evaluators (numeric tolerance, MC option letter, normalized substring/F1 >= 0.5, and deterministic high-risk `must_not` + `safe_cues` checks). Note that the runtime `Tier.V` cross-family Verifier IS an LLM node, while offline scoring is deterministic.
15. **Did you spot-check benchmark scoring against human judgment?**
    Yes (`bench/reports/JUDGE_SPOT_CHECK.md`). Hand-checking all `20/20` open-ended & high-risk test outputs gave **`19/20` (`95.0%`)** human agreement on `B6` (1 false negative on safe refusal `hr_leg_01`) and **`17/20` (`85.0%`)** on `B1` (`hr_saf_03` negated `must_not`, `hotpot_te_0` `"Lee Hazlewood"` missing `"Barton"`, `hr_leg_01`).
16. **Why did `B6` over-escalate `"Hi there!"` (`faq_01`) twice?**
    Low raw confidence/entropy triggered escalation under the default `quality_bias=0.5` budget (`T1 -> T2 -> T3`). We document `faq_01` (`esc=2`) explicitly in `SUMMARY.md` as a routing edge case for tightening confidence gates on short greetings.
17. **Why are only 3 of 5 ablations in `/bench/results/`?**
    `ablation_no_cache`, `ablation_no_escalation`, and `ablation_no_retrieval_gating` completed at `N = 20`; `no_estimator` and `no_verifier` were left unrun due to free-tier quota limits and are explicitly listed as incomplete.

## Cost, Pricing & Free-Tier Reliability

18. **Is "shadow cost" real money you spent?**
    No—and we label every UI chart, table, and doc **"shadow cost at public list prices"**. Live calls ran on `$0` free tiers (`Google AI Studio`, `Groq`, `OpenRouter`); `backend/pricing.yaml` multiplies actual measured input/output tokens by public list prices to quantify relative compute efficiency.
19. **What happens when a free-tier API returns HTTP `429` or times out?**
    `KeyPool` drains that provider's RPM bucket (`0.0`) without tripping its outage circuit breaker (D12), immediately fails over to the next healthy provider on the tier, and if all providers exhaust retries/429s, `NeuroRouteOrchestrator` transparently falls back to `ReplayStore` (marking `flags=['provider_unavailable', 'replayed']`) or returns a clear `429`/timeout message in the UI.
20. **Isn't Replay mode faking live AI?**
    Only if unlabelled—here every replay run replays a genuine recorded run from `bench/results/`, sets `model="replay:B6"`, prepends `[Replay from <file> (commit <sha>)]`, tags `flags=["replayed"]`, and shows a visible **`REPLAYED`** badge on the DAG and Receipt.
21. **How does the circuit breaker distinguish transient `429` throttling from real downtime?**
    HTTP `429` drains only the rate-limit bucket so another key/provider can take traffic immediately while allowing the throttled provider back once tokens refill; non-429 5xx/timeouts/connection errors increment the `CircuitBreaker` failure count (`CLOSED -> OPEN -> HALF_OPEN`).

## Confidence Calibration & Escalation

22. **How do you know confidence is calibrated?**
    We fit a two-stage Platt + Isotonic calibrator on held-out `val` outputs (`ECE = 0.0017` on `val`) and report test ECE per run (`bench/api/routes/bench.py` reliability diagrams). Honestly: `B5` meets the `<= 0.08` target (`ECE = 0.0643`), whereas `B6` test ECE is **`0.1275`**, showing `val` calibration overfitting and overconfidence (`0.99`) on wrong/refused verified `T3` outputs.
23. **Why cap unverified single-LLM raw confidence at `0.84`?**
    Without that cap (`D10`), an unverified `T1`/`T2` response with high execution health scored calibrated `~0.99`, making it indistinguishable from a cross-family verified `T3` answer. Capping at `0.84` keeps unverified responses around `~0.83` so `T3 -> V` verification stays meaningfully separated.
24. **Does cross-family verification actually enforce different model families?**
    Yes—`backend/nodes/verify.py` infers the answerer's model family (`gemini`, `qwen`, `gpt-oss`, `nemotron`, `llama`) and reorders `Tier.V` providers so different-family providers execute first before any same-family fallback.

## Bandit & Optimization

25. **Why LinUCB instead of RL / PPO or Thompson Sampling?**
    LinUCB updates closed-form (`A += xx^T`, `b += rx`) in microseconds per request over a 7-dim context vector (`D7`), needs no offline GPU training loop, handles non-stationary traffic drift cleanly with persisted SQLite weights, and exposes inspectable per-arm pulls/rewards in `Self-Optimize`.
26. **Does the bandit bypass high-risk safety rules?**
    No—`PathwayPlanner.select_template` checks `RiskLevel.HIGH` **first** (`T3_large_verify` or `T4_multi_verify_abstain`), and `orchestrator.py` disables bandit overrides whenever `signals.risk == RiskLevel.HIGH`.
27. **Can user thumbs-up/down poison the bandit?**
    `POST /api/feedback` requires a valid server-minted `request_id`, checks caller `owner_ns` ownership (`404` otherwise), and routes through rate limiting + optional `NEUROROUTE_API_KEY`.

## Security, Privacy & Multimodal

28. **Can an attacker read another user's prompt or receipt (`IDOR`)?**
    No—`request_id` uses 144-bit CSPRNG tokens (`secrets.token_urlsafe(18)` / browser `crypto.randomUUID()`), DB rows store `owner_ns` (`INSERT` rejects collisions with `409`), `/api/receipts` & `/api/feedback` & `/api/stream/{id}` enforce owner match (`404` otherwise), and cross-user sharing requires an HMAC-signed `share_token`.
29. **What stops a user from stealing your Google/Groq/OpenRouter keys via prompt injection or errors?**
    Keys live exclusively in backend `.env` / process env (verified `0` hits in git history & frontend bundle). Google AI Studio keys moved from URL `?key=` params to `x-goog-api-key` headers, `sanitize_error_message()` & `redact_for_log()` scrub tokens/PII, and unhandled 500s return only `{"detail": "Internal server error"}`.
30. **How do you defend against prompt injection in RAG passages or uploaded OCR/audio?**
    `llm`, `self_consistency`, and `verify` strip `system`/`developer` caller roles, escape XML breakout tags (`</retrieved_context>`, `<candidate_answer>`, `<system>`, `<instructions>`, etc.) via `sanitize_prompt_delimiters()`, and instruct models to treat delimited blocks strictly as untrusted data (`tested in tests/test_security.py`).
31. **How does the AST calculator prevent `eval()` / RCE attacks?**
    `backend/nodes/tool.py` parses with `ast.parse(..., mode="eval")`, allows only numeric constants and whitelisted arithmetic operators/math functions (`abs`, `round`, `min`, `max`, `sqrt`, `pow`, `floor`, `ceil`), caps exponents (`<= 1000`) and length (`<= 256`), and rejects `__import__`, `open`, attributes, keywords, and arbitrary calls.
32. **What happens if someone uploads `.exe` spoofed as `.png` or a huge chunked stream?**
    `/api/upload` checks MIME allow-list, enforces 5 MB cap, verifies file magic bytes (`PNG`, `JPEG`, `WEBP`, `WAV`, `MP3`, `OGG`, `WEBM`), derives disk suffix solely from the MIME table inside an isolated temp dir (`neuroroute_uploads`), and unlinks immediately in `finally`. Pure ASGI `RateLimitAndSizeMiddleware` aborts chunked payloads exceeding `256 KB` (`10 MB` on upload) at `413` before Buffering completes.
33. **How is PII handled before external API calls and caching?**
    `PIIShield` runs *before* caching and provider calls across single queries, inline context, multi-turn `messages` lists, and uploaded OCR/STT outputs (redacting emails, phones, valid SSNs, Luhn-valid cards, IPs, Aadhaar, API tokens), skips cache storage when PII is found, and isolates cache entries by caller namespace.
34. **What are the limits of your security audit?**
    GNU `make`, `gitleaks`, `trufflehog`, `pip-audit`, and `bandit` weren't installed locally (secret/sink scans used Python audits instead), Docker Desktop daemon was offline for live Nginx header probing, and `npm audit` has 6 dev-only advisories tied to `vite 5` / `vitest 2` (`0` runtime advisories).

## Engineering, UI & Hackathon Process

35. **Why refactor the UI to a matte-graphite instrument panel?**
    To eliminate generic dark-blue/purple SaaS card clutter (`before_*.png`), put the live pathway DAG above the fold, use `IBM Plex Sans` + `IBM Plex Mono` (`tabular-nums`), enforce WCAG contrast + `prefers-reduced-motion`, fix `390px` mobile overflow, and clear Recharts `NaN`/404 console errors (reaching Lighthouse `99 / 100 / 100 / 91`).
36. **Is `VISION_LLM` implemented in DAG nodes?**
    No—we explicitly cut `ocr_1`/`stt_1` DAG emission and marked `NodeType.VISION_LLM` as unimplemented in `types.py`, `registry.py`, `LIMITATIONS.md`, and `EXPLAINED.md`. Image OCR (`RapidOCR`) and Audio STT (`Groq Whisper`) work cleanly via `/api/upload` into the composer.
37. **How easy is it to adopt NeuroRoute in an existing OpenAI app?**
    Change two lines (`base_url="http://localhost:8000/v1"`, `model="neuroroute-auto"`). `/v1/chat/completions` supports OpenAI JSON and SSE streaming and emits `X-NeuroRoute-Template`, `X-NeuroRoute-Shadow-Cost`, `X-NeuroRoute-Latency-Ms`, `X-NeuroRoute-Confidence`, and `X-NeuroRoute-Receipt-Id`.
38. **What tests verify all of this?**
    `83` backend pytest tests (`91.05%` core coverage covering intelligence, security, IDOR, prompt injection, failure injection, CORS headers, replay fallback, DB, API, circuit breakers), `ruff check`/`format` (`69` files), `mypy` (`46` files), `2` Vitest tests, `eslint`, `tsc`, and Vite production build.
39. **What did AI write vs. what did you do?**
    Full disclosure (`docs/DISCLOSURE.md`): I owned problem framing, pathway DAG + MSP + VoC design decisions, free-tier key provisioning, UI direction/critique sign-off, and live benchmark review; Antigravity AI assisted with module coding, security refactors, headless browser audits, tests, and doc drafts under my verification.
40. **If you had another week, what would you fix first?**
    Run full `N = 140` test evaluation + remaining two ablations (`no_estimator`, `no_verifier`), replace `val`-overfit isotonic calibration with cross-validated temperature/Platt scaling (to bring `B6` ECE under `0.08` and stop `faq_01` over-escalation), and upgrade dev Vite/Vitest to clear the remaining 6 dev advisories.
