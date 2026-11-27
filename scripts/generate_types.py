"""NeuroRoute — Generate TypeScript interfaces from Pydantic models."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TS_OUTPUT = PROJECT_ROOT / "frontend" / "src" / "types" / "generated.ts"

CONTENT = """// AUTO-GENERATED from backend/core/types.py — DO NOT EDIT MANUALLY.
// Re-generate via: python scripts/generate_types.py

export type RiskLevel = "low" | "med" | "high";

export type NodeType =
  | "llm"
  | "retrieve"
  | "verify"
  | "self_consistency"
  | "tool"
  | "cache"
  | "ocr"
  | "stt"
  | "vision_llm";

export type NodeStatus = "pending" | "running" | "success" | "error" | "timeout" | "skipped";

export type Tier = "T0" | "T1" | "T2" | "T3" | "V";

export type ProviderName = "google_ai" | "groq" | "openrouter" | "local";

export interface ComplexitySignals {
  difficulty: number;
  risk: RiskLevel;
  p_retrieval: number;
  p_tool: number;
  modalities: string[];
  est_tokens: number;
  domain_flags: string[];
}

export interface Budget {
  max_shadow_cost: number;
  max_latency_ms: number;
  max_escalations: number;
}

export interface PolicyDial {
  quality_bias: number;
}

export interface DAGNode {
  id: string;
  type: NodeType;
  tier?: Tier | null;
  config: Record<string, unknown>;
  depends_on: string[];
}

export interface StopPolicy {
  confidence_thresholds: Record<string, number>;
  value_ratio_threshold: number;
  allow_abstain: boolean;
}

export interface PathwayPlan {
  request_id: string;
  signals: ComplexitySignals;
  budget: Budget;
  nodes: DAGNode[];
  stop_policy: StopPolicy;
  template_id: string;
  planner_version: string;
  created_at: number;
}

export interface NodeSignals {
  logprob_mean?: number | null;
  agreement?: number | null;
  support?: number | null;
  tool_match?: number | null;
  entailment?: number | null;
}

export interface NodeResult {
  id: string;
  type: NodeType;
  status: NodeStatus;
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  shadow_cost: number;
  output?: string | null;
  output_ref?: string | null;
  signals: NodeSignals;
  provider?: ProviderName | null;
  model_id?: string | null;
  error?: string | null;
  started_at?: number | null;
  finished_at?: number | null;
}

export interface ConfidenceReport {
  final: number;
  raw: number;
  components: Record<string, number>;
  calibrated: boolean;
  ece?: number | null;
}

export interface Escalation {
  reason: string;
  from_template: string;
  to_template: string;
  confidence_before: number;
  confidence_after?: number | null;
  cost_of_escalation: number;
}

export interface Counterfactual {
  fixed_cost: number;
  fixed_latency: number;
  savings_pct: number;
  latency_savings_pct: number;
  source: "measured" | "estimated";
}

export interface ReceiptTotals {
  shadow_cost: number;
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  nodes_executed: number;
}

export interface RouteReceipt {
  request_id: string;
  query: string;
  answer?: string | null;
  plans: PathwayPlan[];
  node_results: NodeResult[];
  escalations: Escalation[];
  totals: ReceiptTotals;
  confidence?: ConfidenceReport | null;
  counterfactual?: Counterfactual | null;
  provenance: string[];
  flags: string[];
  created_at: number;
  git_commit?: string | null;
}

export interface RouteResponse {
  request_id: string;
  answer: string;
  receipt: RouteReceipt;
  model: string;
}

export interface SSENodeEvent {
  event_type: "node_start" | "node_complete" | "node_error" | "escalation" | "done";
  request_id: string;
  node_id?: string | null;
  node_type?: string | null;
  data: Record<string, unknown>;
  timestamp: number;
}

export interface BanditArm {
  arm_id: string;
  pulls: number;
  total_reward: number;
  avg_reward: number;
  theta: number[];
  A_inv_diag: number[];
}

export interface BanditState {
  algorithm: string;
  alpha: number;
  context_dim: number;
  arms: Record<string, BanditArm>;
  total_rounds: number;
  updated_at: number;
}

export interface ProviderStatus {
  name: ProviderName;
  healthy: boolean;
  circuit_open: boolean;
  requests_today: number;
  tokens_today: number;
  last_error?: string | null;
}

export interface BenchmarkResult {
  query_id: string;
  system_id: string;
  answer?: string | null;
  correct?: boolean | null;
  score?: number | null;
  shadow_cost: number;
  latency_ms: number;
  tokens_total: number;
  template_used?: string | null;
  escalations: number;
  confidence?: number | null;
  abstained: boolean;
  error?: string | null;
}

export interface BenchmarkRunSummary {
  file: string;
  run_id: string;
  system_id: string;
  split: string;
  timestamp: number;
  git_commit?: string | null;
  summary: Record<string, number>;
}
"""


def main() -> None:
    TS_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(TS_OUTPUT, "w", encoding="utf-8") as f:
        f.write(CONTENT)
    print(f"Wrote TypeScript contracts to {TS_OUTPUT}")


if __name__ == "__main__":
    main()
