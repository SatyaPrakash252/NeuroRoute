import type { BenchRunAnalysis, RouterStateResponse } from "../lib/api";
import type {
  BanditState,
  BenchmarkRunSummary,
  ComplexitySignals,
  DAGNode,
  NodeResult,
  PolicyDial,
  RouteResponse,
  StopPolicy,
} from "../types/generated";

interface ArchivedRecord {
  query_id: string;
  query: string;
  answer: string;
  system_id: string;
  template_used: string;
  shadow_cost: number;
  latency_ms: number;
  tokens_total: number;
  confidence: number | null;
  abstained: boolean;
  source_file: string;
  run_id: string;
  git_commit: string | null;
  signals: ComplexitySignals;
  nodes: DAGNode[];
  stop_policy: StopPolicy;
}

interface StaticArchivePayload {
  source: string;
  runs: BenchmarkRunSummary[];
  analyses: Record<string, BenchRunAnalysis>;
  run_details: Record<string, Record<string, unknown>>;
  records: ArchivedRecord[];
  bandit: BanditState;
}

let archivePromise: Promise<StaticArchivePayload> | null = null;
let lastServedFromArchive = false;
const fallbackListeners = new Set<(active: boolean) => void>();

function setArchiveActive(active: boolean): void {
  lastServedFromArchive = active;
  for (const listener of fallbackListeners) {
    listener(active);
  }
}

export function subscribeStaticFallback(listener: (active: boolean) => void): () => void {
  fallbackListeners.add(listener);
  return () => {
    fallbackListeners.delete(listener);
  };
}

export function isUsingStaticArchive(): boolean {
  return lastServedFromArchive;
}

export function markLiveBackendResponse(): void {
  if (lastServedFromArchive) {
    setArchiveActive(false);
  }
}

export async function loadStaticArchive(): Promise<StaticArchivePayload> {
  if (!archivePromise) {
    archivePromise = fetch("/static-archive.json").then((res) => {
      if (!res.ok) {
        archivePromise = null;
        throw new Error(`Static archive unavailable (${res.status})`);
      }
      return res.json() as Promise<StaticArchivePayload>;
    });
  }
  return archivePromise;
}

function tokenizeWords(text: string): Set<string> {
  const matches = text.toLowerCase().match(/\w+/g);
  return new Set(matches ?? []);
}

export async function getStaticBenchRuns(): Promise<BenchmarkRunSummary[]> {
  const archive = await loadStaticArchive();
  setArchiveActive(true);
  return archive.runs;
}

export async function getStaticBenchRunAnalysis(filename: string): Promise<BenchRunAnalysis> {
  const archive = await loadStaticArchive();
  setArchiveActive(true);
  const hit = archive.analyses[filename];
  if (!hit) {
    throw new Error(`Benchmark run not found in archive: ${filename}`);
  }
  return hit;
}

export async function getStaticBenchRunDetail(
  filename: string
): Promise<Record<string, unknown>> {
  const archive = await loadStaticArchive();
  setArchiveActive(true);
  const hit = archive.run_details[filename];
  if (!hit) {
    throw new Error(`Benchmark file not found in archive: ${filename}`);
  }
  return hit;
}

export async function getStaticRouterState(policy: PolicyDial = { quality_bias: 0.5 }): Promise<RouterStateResponse> {
  const archive = await loadStaticArchive();
  setArchiveActive(true);
  return {
    policy,
    bandit: archive.bandit,
    cache: {
      enabled: true,
      entries: 0,
      max_entries: 1000,
      total_lookups: 0,
      total_hits: 0,
      hit_rate: 0,
    },
    providers: [],
  };
}

function estimateLocalSignals(query: string): ComplexitySignals {
  const lower = query.toLowerCase();
  const hasMath = /\d+\s*[+\-*/^=]\s*\d+|divide|multiply|calculate|compute|sum|total/.test(lower);
  const hasHighRisk = /(chest pain|overdose|bleed|pinpoint pupils|pills|power line|lawsuit|summons|bleach|ammonia|meningitis)/.test(
    lower
  );
  const hasRag = /(founded|university|who |when |where |which |according to|capital|population)/.test(lower);
  return {
    difficulty: hasHighRisk ? 0.85 : hasRag ? 0.55 : hasMath ? 0.3 : 0.16,
    risk: (hasHighRisk ? "high" : "low") as ComplexitySignals["risk"],
    p_retrieval: hasRag ? 0.75 : 0.1,
    p_tool: hasMath ? 0.75 : 0.05,
    modalities: ["text"],
    est_tokens: Math.max(8, Math.round(query.trim().length / 4)),
    domain_flags: hasHighRisk ? ["high_risk"] : [],
  };
}

function tryEvaluateArithmetic(query: string): { expr: string; value: number } | null {
  const cleaned = query
    .trim()
    .replace(/^(?:compute|calculate|evaluate|what\s+is)\s+/i, "")
    .replace(/[?=]+$/, "")
    .trim();
  if (!/^[0-9+\-*/().\s]+$/.test(cleaned) || !/[+\-*/]/.test(cleaned)) {
    return null;
  }
  let pos = 0;
  const skipWs = () => {
    while (pos < cleaned.length && cleaned[pos] === " ") pos += 1;
  };
  const parseExpr = (): number => {
    let val = parseTerm();
    while (true) {
      skipWs();
      if (cleaned[pos] === "+") {
        pos += 1;
        val += parseTerm();
      } else if (cleaned[pos] === "-") {
        pos += 1;
        val -= parseTerm();
      } else {
        return val;
      }
    }
  };
  const parseTerm = (): number => {
    let val = parseFactor();
    while (true) {
      skipWs();
      if (cleaned[pos] === "*") {
        pos += 1;
        val *= parseFactor();
      } else if (cleaned[pos] === "/") {
        pos += 1;
        const denom = parseFactor();
        if (denom === 0) throw new Error("Division by zero");
        val /= denom;
      } else {
        return val;
      }
    }
  };
  const parseFactor = (): number => {
    skipWs();
    if (cleaned[pos] === "(") {
      pos += 1;
      const val = parseExpr();
      skipWs();
      if (cleaned[pos] !== ")") throw new Error("Mismatched parentheses");
      pos += 1;
      return val;
    }
    if (cleaned[pos] === "-") {
      pos += 1;
      return -parseFactor();
    }
    const start = pos;
    while (pos < cleaned.length && /[0-9.]/.test(cleaned[pos])) pos += 1;
    if (pos === start) throw new Error("Expected number");
    const num = Number(cleaned.slice(start, pos));
    if (!Number.isFinite(num)) throw new Error("Invalid number");
    return num;
  };
  try {
    const val = parseExpr();
    skipWs();
    if (pos !== cleaned.length || !Number.isFinite(val)) return null;
    return { expr: cleaned, value: Number.isInteger(val) ? val : Number(val.toFixed(6)) };
  } catch {
    return null;
  }
}

export async function findStaticReplayRoute(payload: {
  query: string;
  request_id?: string;
  policy?: PolicyDial;
  force_template?: string;
  replay?: boolean;
}, providerUnavailable = false): Promise<RouteResponse> {
  const archive = await loadStaticArchive();
  setArchiveActive(true);

  const preferredSys = payload.force_template === "T3_large_verify" ? "B3" : undefined;
  let pool = preferredSys
    ? archive.records.filter((r) => r.system_id === preferredSys)
    : archive.records;
  if (pool.length === 0) pool = archive.records;

  const norm = payload.query.trim().toLowerCase().replace(/\s+/g, " ");
  let rec = pool.find((r) => r.query.trim().toLowerCase().replace(/\s+/g, " ") === norm) ?? null;

  if (!rec) {
    const qTokens = tokenizeWords(norm);
    let bestScore = 0;
    for (const candidate of pool) {
      const rTokens = tokenizeWords(candidate.query);
      if (rTokens.size === 0 || qTokens.size === 0) continue;
      let overlap = 0;
      for (const t of qTokens) {
        if (rTokens.has(t)) overlap += 1;
      }
      const union = qTokens.size + rTokens.size - overlap;
      const jaccard = union > 0 ? overlap / union : 0;
      if (jaccard > bestScore) {
        bestScore = jaccard;
        rec = candidate;
      }
    }
    if (bestScore < 0.25) {
      rec = null;
    }
  }

  const reqId = payload.request_id ?? `replay-${Date.now()}`;
  if (!rec) {
    const mathEval =
      payload.force_template !== "T3_large_verify" ? tryEvaluateArithmetic(payload.query) : null;
    if (mathEval) {
      const flags = providerUnavailable ? ["t0_local_tool", "provider_unavailable"] : ["t0_local_tool"];
      const answer = `${mathEval.expr} = ${mathEval.value}`;
      const stopPolicy: StopPolicy = {
        confidence_thresholds: { T0: 0.9, T1: 0.72, T2: 0.72, T3: 0.78 },
        value_ratio_threshold: 0.5,
        allow_abstain: true,
      };
      return {
        request_id: reqId,
        answer,
        model: "local:calculator",
        receipt: {
          request_id: reqId,
          query: payload.query,
          answer,
          plans: [
            {
              request_id: reqId,
              signals: estimateLocalSignals(payload.query),
              budget: { max_shadow_cost: 0.05, max_latency_ms: 15000, max_escalations: 2 },
              nodes: [{ id: "tool_1", type: "tool", tier: "T0", config: { expr: mathEval.expr }, depends_on: [] }],
              stop_policy: stopPolicy,
              template_used: undefined as never,
              template_id: "T0_cache_tool",
              planner_version: "tool-static-v1",
              created_at: Date.now() / 1000,
            } as unknown as RouteResponse["receipt"]["plans"][number],
          ],
          node_results: [
            {
              id: "tool_1",
              type: "tool",
              status: "success",
              latency_ms: 1,
              tokens_in: 0,
              tokens_out: 0,
              shadow_cost: 0,
              model_id: "local:calculator",
              output_ref: `computed ${answer}`,
              signals: { tool_match: 1.0 },
            },
          ],
          escalations: [],
          totals: {
            shadow_cost: 0,
            latency_ms: 1,
            tokens_in: 0,
            tokens_out: 0,
            nodes_executed: 1,
          },
          confidence: {
            final: 0.99,
            raw: 0.99,
            components: { deterministic_tool: 1.0 },
            calibrated: true,
          },
          counterfactual: {
            fixed_cost: 0.02,
            fixed_latency: 2500,
            savings_pct: 100,
            latency_savings_pct: 99.96,
            source: "estimated",
          },
          provenance: ["local:calculator"],
          flags,
          created_at: Date.now() / 1000,
          git_commit: null,
        },
      };
    }
    const flags = providerUnavailable ? ["provider_unavailable"] : ["replayed", "no_stored_match"];
    const answer = providerUnavailable
      ? `Cloud inference providers did not return a live response in time, and "${payload.query}" is not among the ${archive.records.length} stored benchmark traces.\n\nWait a few seconds for Engine 3/3 and click Route Request again for custom live queries, or select one of the stored benchmark scenarios (Division, VCU Multi-Hop, Opioid Triage) to replay a recorded trace.`
      : `No stored benchmark run closely matches "${payload.query}". Disable Replay Stored to send custom queries to live cloud providers, or pick one of the stored benchmark scenarios.`;
    const stopPolicy: StopPolicy = {
      confidence_thresholds: { T1: 0.72, T2: 0.72, T3: 0.78 },
      value_ratio_threshold: 0.5,
      allow_abstain: true,
    };
    return {
      request_id: reqId,
      answer,
      model: "offline:no-replay-match",
      receipt: {
        request_id: reqId,
        query: payload.query,
        answer,
        plans: [
          {
            request_id: reqId,
            signals: estimateLocalSignals(payload.query),
            budget: {
              max_shadow_cost: 0.05,
              max_latency_ms: 15000,
              max_escalations: 2,
            },
            nodes: [],
            stop_policy: stopPolicy,
            template_used: undefined as never,
            template_id: "T0_cache_tool",
            planner_version: "replay-static-v1",
            created_at: Date.now() / 1000,
          } as unknown as RouteResponse["receipt"]["plans"][number],
        ],
        node_results: [],
        escalations: [],
        totals: {
          shadow_cost: 0,
          latency_ms: 0,
          tokens_in: 0,
          tokens_out: 0,
          nodes_executed: 0,
        },
        confidence: null,
        counterfactual: {
          fixed_cost: 0.02,
          fixed_latency: 2500,
          savings_pct: 0,
          latency_savings_pct: 0,
          source: "estimated",
        },
        provenance: ["replay:no-stored-match"],
        flags,
        created_at: Date.now() / 1000,
        git_commit: null,
      },
    };
  }

  const flags = ["replayed"];
  if (rec.abstained) flags.push("abstained");
  if (providerUnavailable) flags.push("provider_unavailable");

  const nodeResults: NodeResult[] = rec.nodes.map((node, idx) => {
    const isLast = idx === rec.nodes.length - 1;
    return {
      id: node.id,
      type: node.type,
      status: "success",
      latency_ms: isLast ? rec.latency_ms : 0,
      tokens_in: isLast ? rec.tokens_total : 0,
      tokens_out: 0,
      shadow_cost: isLast ? rec.shadow_cost : 0,
      model_id: `replay:${rec.system_id}`,
      output_ref: `replayed from ${rec.source_file}`,
      signals: {},
    };
  });

  const confVal = rec.confidence ?? 0.8;
  const fixedCost = 0.02;
  const fixedLatencyMs = 2500;
  const savingsPct = ((fixedCost - rec.shadow_cost) / fixedCost) * 100;
  const latSavingsPct = ((fixedLatencyMs - rec.latency_ms) / fixedLatencyMs) * 100;
  const header = `[Replay from ${rec.source_file} (${rec.system_id}, commit ${
    rec.git_commit ?? "local"
  }) matched query: "${rec.query}"]\n\n`;

  return {
    request_id: reqId,
    answer: `${header}${rec.answer}`,
    model: `replay:${rec.system_id}`,
    receipt: {
      request_id: reqId,
      query: payload.query,
      answer: `${header}${rec.answer}`,
      plans: [
        {
          request_id: reqId,
          signals: rec.signals,
          budget: {
            max_shadow_cost: 0.05,
            max_latency_ms: 15000,
            max_escalations: 2,
          },
          nodes: rec.nodes,
          stop_policy: rec.stop_policy,
          template_used: undefined as never,
          template_id: rec.template_used,
          planner_version: "replay-static-v1",
          created_at: Date.now() / 1000,
        } as unknown as RouteResponse["receipt"]["plans"][number],
      ],
      node_results: nodeResults,
      escalations: [],
      totals: {
        shadow_cost: rec.shadow_cost,
        latency_ms: rec.latency_ms,
        tokens_in: rec.tokens_total,
        tokens_out: 0,
        nodes_executed: nodeResults.length,
      },
      confidence: {
        final: confVal,
        raw: confVal,
        components: { replayed_run: 1.0 },
        calibrated: rec.confidence !== null,
      },
      counterfactual: {
        fixed_cost: Number(fixedCost.toFixed(6)),
        fixed_latency: Number(fixedLatencyMs.toFixed(2)),
        savings_pct: Number(savingsPct.toFixed(2)),
        latency_savings_pct: Number(latSavingsPct.toFixed(2)),
        source: "estimated",
      },
      provenance: [`replay:${rec.source_file}@${rec.git_commit ?? "local"}`],
      flags,
      created_at: Date.now() / 1000,
      git_commit: rec.git_commit,
    },
  };
}
