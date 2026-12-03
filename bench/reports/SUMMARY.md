# NeuroRoute Benchmark Report

Generated strictly from stored run files in `/bench/results/`.

| System | Split | N | Accuracy | Shadow $/1k | p50 (ms) | p95 (ms) | ECE | Source File |
|---|---|---:|---:|---:|---:|---:|---:|---|
| B1 | test | 30 | 83.33% | \$0.0717 | 742.5 | 1719.0 | None | `20261127_190408_6b2c8a5_B1_test.json` |
| B2 | test | 30 | 83.33% | \$3.2973 | 867.0 | 5094.0 | None | `20261127_190408_6b2c8a5_B2_test.json` |
| B3 | test | 30 | 86.67% | \$4.2033 | 3265.0 | 9922.0 | 0.125 | `20261127_190408_6b2c8a5_B3_test.json` |
| B4 | test | 30 | 83.33% | \$0.9947 | 711.0 | 6969.0 | 0.18 | `20261127_190408_6b2c8a5_B4_test.json` |
| B5 | test | 30 | 80.00% | \$1.0976 | 851.0 | 6032.0 | 0.0643 | `20261127_190408_6b2c8a5_B5_test.json` |
| B6 | test | 30 | 86.67% | \$2.3738 | 1585.5 | 6172.0 | 0.1275 | `20261127_190408_6b2c8a5_B6_test.json` |
| ablation_no_cache | test | 20 | 85.00% | \$1.1424 | 656.5 | 4375.0 | 0.1302 | `ablation_no_cache_20261127_191829.json` |
| ablation_no_escalation | test | 20 | 85.00% | \$0.4328 | 797.0 | 2609.0 | 0.0833 | `ablation_no_escalation_20261127_191717.json` |
| ablation_no_retrieval_gating | test | 20 | 95.00% | \$1.5459 | 679.5 | 4219.0 | 0.0842 | `ablation_no_retrieval_gating_20261127_191940.json` |
