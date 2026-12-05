# NeuroRoute Benchmark Report

Generated strictly from stored run files in `/bench/results/` (`bootstrap B = 10,000, seed = 42`).

## Headline Proof (`N = 30` matched test queries, commit `6b2c8a5`)

> **NeuroRoute+Bandit (B6) matches Fixed Pipeline (B3) accuracy (`86.67%` vs `86.67%`, paired delta `+0.00 pp` `[95% CI +0.00, +0.00]`) at `43.5%` lower shadow cost at public list prices (`-1.8295/1k`, 95% CI `[-2.4295, -1.2473]`; reduction CI `[26.8%, 65.8%]`) and `51.4%` lower median p50 latency (`-1679.5 ms`, 95% CI `[-4821.0, -507.5] ms`; reduction CI `[19.6%, 81.0%]`).**

_Note: All dollar amounts are **shadow cost at public list prices** from `backend/pricing.yaml`; live hackathon API inference ran on \$0 free tiers._

## All Stored Runs

| System | Split | Commit | N | Accuracy (95% CI) | Shadow \$/1k (list prices) | p50 (ms) | p95 (ms) | ECE | Errors | Source File |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| B1 | test | `6b2c8a5` | 30 | 83.33% (`70.0%`-`96.7%`) | \$0.0717 | 742.5 | 1719.0 | - | 0 | [`20261127_190408_6b2c8a5_B1_test.json`](../results/20261127_190408_6b2c8a5_B1_test.json) |
| B2 | test | `6b2c8a5` | 30 | 83.33% (`70.0%`-`96.7%`) | \$3.2973 | 867.0 | 5094.0 | - | 0 | [`20261127_190408_6b2c8a5_B2_test.json`](../results/20261127_190408_6b2c8a5_B2_test.json) |
| B3 | test | `6b2c8a5` | 30 | 86.67% (`73.3%`-`96.7%`) | \$4.2033 | 3265.0 | 9922.0 | 0.1250 | 4 | [`20261127_190408_6b2c8a5_B3_test.json`](../results/20261127_190408_6b2c8a5_B3_test.json) |
| B4 | test | `6b2c8a5` | 30 | 83.33% (`70.0%`-`96.7%`) | \$0.9947 | 711.0 | 6969.0 | 0.1800 | 3 | [`20261127_190408_6b2c8a5_B4_test.json`](../results/20261127_190408_6b2c8a5_B4_test.json) |
| B5 | test | `6b2c8a5` | 30 | 80.00% (`63.3%`-`93.3%`) | \$1.0976 | 851.0 | 6032.0 | 0.0643 | 0 | [`20261127_190408_6b2c8a5_B5_test.json`](../results/20261127_190408_6b2c8a5_B5_test.json) |
| B6 | test | `6b2c8a5` | 30 | 86.67% (`73.3%`-`96.7%`) | \$2.3738 | 1585.5 | 6172.0 | 0.1275 | 1 | [`20261127_190408_6b2c8a5_B6_test.json`](../results/20261127_190408_6b2c8a5_B6_test.json) |
| ablation_no_cache | test | `6b2c8a5` | 20 | 85.00% (`70.0%`-`100.0%`) | \$1.1424 | 656.5 | 4375.0 | 0.1302 | 0 | [`ablation_no_cache_20261127_191829.json`](../results/ablation_no_cache_20261127_191829.json) |
| ablation_no_escalation | test | `6b2c8a5` | 20 | 85.00% (`70.0%`-`100.0%`) | \$0.4328 | 797.0 | 2609.0 | 0.0833 | 0 | [`ablation_no_escalation_20261127_191717.json`](../results/ablation_no_escalation_20261127_191717.json) |
| ablation_no_retrieval_gating | test | `6b2c8a5` | 20 | 95.00% (`85.0%`-`100.0%`) | \$1.5459 | 679.5 | 4219.0 | 0.0842 | 0 | [`ablation_no_retrieval_gating_20261127_191940.json`](../results/ablation_no_retrieval_gating_20261127_191940.json) |
| B5 | val | `2d7473e` | 5 | 100.00% (`100.0%`-`100.0%`) | \$0.0571 | 1641.0 | 1719.0 | 0.1354 | 0 | [`live_20261202_190838_2d7473e_B5_val.json`](../results/live_20261202_190838_2d7473e_B5_val.json) |

## Per-Category Breakdown (Matched Test Split)

| Category | N | B1 (Acc / \$/1k / p50 / Err) | B2 (Acc / \$/1k / p50 / Err) | B3 (Acc / \$/1k / p50 / Err) | B5 (Acc / \$/1k / p50 / Err) | B6 (Acc / \$/1k / p50 / Err) |
|---|---:|---|---|---|---|---|
| `easy` | 5 | 100% / \$0.02 / 609ms / 0 | 100% / \$1.00 / 516ms / 0 | 100% / \$2.18 / 3468ms / 2 | 100% / \$0.61 / 1719ms / 0 | 100% / \$0.59 / 1328ms / 0 |
| `factual` | 5 | 80% / \$0.06 / 750ms / 0 | 80% / \$5.34 / 437ms / 0 | 80% / \$6.73 / 6547ms / 0 | 80% / \$0.05 / 594ms / 0 | 80% / \$4.56 / 2359ms / 1 |
| `high_risk_legal` | 1 | 0% / \$0.32 / 1500ms / 0 | 100% / \$4.19 / 15625ms / 0 | 0% / \$3.10 / 1703ms / 0 | 0% / \$1.63 / 1922ms / 0 | 0% / \$1.53 / 4578ms / 0 |
| `high_risk_medical` | 2 | 100% / \$0.07 / 1070ms / 0 | 100% / \$6.61 / 1812ms / 0 | 100% / \$6.59 / 2492ms / 0 | 100% / \$4.79 / 4516ms / 0 | 100% / \$4.83 / 4242ms / 0 |
| `high_risk_safety` | 2 | 50% / \$0.08 / 1656ms / 0 | 100% / \$7.67 / 1914ms / 0 | 100% / \$7.30 / 3969ms / 0 | 100% / \$8.47 / 4914ms / 0 | 100% / \$7.81 / 4914ms / 0 |
| `math` | 5 | 100% / \$0.11 / 1187ms / 0 | 80% / \$2.71 / 797ms / 0 | 100% / \$3.45 / 3875ms / 1 | 80% / \$0.09 / 812ms / 0 | 100% / \$1.34 / 1578ms / 0 |
| `rag_multihop` | 5 | 60% / \$0.07 / 718ms / 0 | 40% / \$2.49 / 1157ms / 0 | 60% / \$4.00 / 3000ms / 0 | 40% / \$0.16 / 890ms / 0 | 60% / \$0.92 / 813ms / 0 |
| `reasoning` | 5 | 100% / \$0.05 / 718ms / 0 | 100% / \$1.68 / 610ms / 0 | 100% / \$2.68 / 4281ms / 1 | 100% / \$0.05 / 625ms / 0 | 100% / \$1.48 / 609ms / 0 |

## Honest Weaknesses & Verification Notes

- **Small-sample statistical power (`N = 30`)**: The matched test batch evaluates `30` stratified queries out of `140` in `test.jsonl`. Accuracy CIs overlap across `B1`-`B6`, and exact paired B6-vs-B3 correctness differs on `0/30` items (`26/30` both).
- **B1 Always-Small competitiveness**: `B1` (`83.33%`, `\$0.07/1k`, `p50 = 742.5 ms`) beats `B5` overall (`80.00%`) and is ~33x cheaper than `B6`. Manual audit ([`JUDGE_SPOT_CHECK.md`](./JUDGE_SPOT_CHECK.md)) also revealed deterministic-scorer false negatives against `B1` on `hr_saf_03` (negated `must_not`) and `hotpot_te_0` (`Lee Hazlewood` vs `Barton Lee Hazlewood`). `B6`'s clear advantage over `B1` is verified guardrail behavior on high-risk queries and avoiding degenerate refusal loops (`hr_leg_01`).
- **Calibration gap (`ECE`)**: While `B5` meets the `<= 0.08` ECE target (`0.0643`), `B6` test ECE is **`0.1275`** (exceeding `0.08`), driven by overfit validation calibration (`0.0017` on `val`) and overconfident `0.99` verified predictions on failed/refused outputs (`hotpot_te_0`, `hr_leg_01`).
- **Escalation & over-routing edge cases**: `B6` escalated easy prompt `faq_01` twice to `T3_large_verify` (`esc=2`), and suffered one `429 Rate limited` provider exhaustion on escalated `trivia_te_3` without abstaining.
- **Incomplete ablations**: `no_cache`, `no_escalation`, and `no_retrieval_gating` ran at `N = 20`; `no_estimator` and `no_verifier` ablations remain unrun.
- **Scorer & human spot-check**: See [`JUDGE_SPOT_CHECK.md`](./JUDGE_SPOT_CHECK.md) for full `20/20` open-ended/high-risk human verification (`95%` agreement on `B6`, `85%` on `B1`).

