import type {
  BanditState,
  BenchmarkRunSummary,
  PolicyDial,
  ProviderStatus,
  RouteResponse,
  SSENodeEvent,
} from "../types/generated";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";
const ENV_API_KEY = import.meta.env.VITE_API_KEY ?? "";
const STORAGE_API_KEY = "neuroroute_api_key";

export function getApiKey(): string {
  if (ENV_API_KEY) return ENV_API_KEY;
  if (typeof window !== "undefined") {
    return window.localStorage.getItem(STORAGE_API_KEY) ?? "";
  }
  return "";
}

export function setApiKey(key: string): void {
  if (typeof window !== "undefined") {
    const trimmed = key.trim();
    if (trimmed) {
      window.localStorage.setItem(STORAGE_API_KEY, trimmed);
    } else {
      window.localStorage.removeItem(STORAGE_API_KEY);
    }
  }
}

export function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = { ...(extra ?? {}) };
  const key = getApiKey();
  if (key) {
    headers["Authorization"] = `Bearer ${key}`;
  }
  return headers;
}

export interface BenchRunAnalysis {
  file: string;
  system_id: string;
  split: string;
  categories: {
    category: string;
    count: number;
    accuracy_pct: number;
    shadow_cost_per_1k: number;
    p50_latency_ms: number;
  }[];
  reliability_bins: {
    bin: string;
    bin_mid: number;
    count: number;
    avg_confidence: number | null;
    accuracy: number | null;
  }[];
  ece: number | null;
}

export interface HealthResponse {
  status: string;
  providers: ProviderStatus[];
  cache: {
    enabled: boolean;
    entries: number;
    max_entries: number;
    total_lookups: number;
    total_hits: number;
    hit_rate: number;
  };
  policy: PolicyDial;
  bandit_rounds: number;
}

export interface RouterStateResponse {
  policy: PolicyDial;
  bandit: BanditState;
  cache: HealthResponse["cache"];
  providers: ProviderStatus[];
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error(`Health check failed: ${res.status}`);
  return res.json() as Promise<HealthResponse>;
}

export async function routeQuery(payload: {
  query: string;
  request_id?: string;
  policy?: PolicyDial;
  persona?: string;
  max_shadow_cost?: number;
  max_latency_ms?: number;
  max_escalations?: number;
  force_template?: string;
  replay?: boolean;
}): Promise<RouteResponse> {
  const res = await fetch(`${API_BASE}/api/route`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({
      messages: [{ role: "user", content: payload.query }],
      request_id: payload.request_id,
      policy: payload.policy,
      persona: payload.persona,
      force_template: payload.force_template,
      replay: payload.replay ?? false,
      budget:
        payload.max_shadow_cost !== undefined
          ? {
              max_shadow_cost: payload.max_shadow_cost,
              max_latency_ms: payload.max_latency_ms ?? 15000,
              max_escalations: payload.max_escalations ?? 2,
            }
          : undefined,
    }),
  });
  if (!res.ok) {
    const raw = await res.text();
    let detail = raw;
    try {
      const parsed = JSON.parse(raw) as { detail?: string };
      if (parsed.detail) detail = parsed.detail;
    } catch {
      // Keep raw text when response is not JSON
    }
    if (res.status === 429) {
      throw new Error(`Provider/demo rate limit reached (429): ${detail}. Use Replay Stored Run or retry shortly.`);
    }
    if (res.status === 504 || res.status === 408) {
      throw new Error(`Request timed out (${res.status}): ${detail}. Try Replay Stored Run mode.`);
    }
    throw new Error(`Route request failed (${res.status}): ${detail}`);
  }
  return res.json() as Promise<RouteResponse>;
}

export function subscribeToStream(
  requestId: string,
  onEvent: (ev: SSENodeEvent) => void,
  onError?: () => void
): () => void {
  const key = getApiKey();
  const qs = key ? `?api_key=${encodeURIComponent(key)}` : "";
  const es = new EventSource(`${API_BASE}/api/stream/${requestId}${qs}`);
  const eventTypes = ["node_start", "node_complete", "node_error", "escalation", "done"];
  for (const t of eventTypes) {
    es.addEventListener(t, (e: MessageEvent) => {
      try {
        const parsed = JSON.parse(e.data) as SSENodeEvent;
        onEvent(parsed);
        if (parsed.event_type === "done") {
          es.close();
        }
      } catch {
        // Ignore malformed SSE event
      }
    });
  }
  es.onerror = () => {
    es.close();
    if (onError) onError();
  };
  return () => es.close();
}

export async function submitFeedback(
  requestId: string,
  rating: "up" | "down"
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/feedback`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ request_id: requestId, rating }),
  });
  if (!res.ok) throw new Error(`Feedback failed: ${res.status}`);
}

export async function updatePolicy(policy: PolicyDial): Promise<PolicyDial> {
  const res = await fetch(`${API_BASE}/api/policy`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(policy),
  });
  if (!res.ok) throw new Error(`Policy update failed: ${res.status}`);
  const data = (await res.json()) as { policy: PolicyDial };
  return data.policy;
}

export async function fetchRouterState(): Promise<RouterStateResponse> {
  const res = await fetch(`${API_BASE}/api/router/state`, { headers: authHeaders() });
  if (!res.ok) throw new Error(`Router state failed: ${res.status}`);
  return res.json() as Promise<RouterStateResponse>;
}

export async function fetchBenchRuns(): Promise<BenchmarkRunSummary[]> {
  const res = await fetch(`${API_BASE}/api/bench/runs`, { headers: authHeaders() });
  if (!res.ok) throw new Error(`Bench runs failed: ${res.status}`);
  return res.json() as Promise<BenchmarkRunSummary[]>;
}

export async function fetchBenchRunDetail(filename: string): Promise<Record<string, unknown>> {
  const res = await fetch(`${API_BASE}/api/bench/runs/${encodeURIComponent(filename)}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(`Bench detail failed: ${res.status}`);
  return res.json() as Promise<Record<string, unknown>>;
}

export async function fetchBenchRunAnalysis(filename: string): Promise<BenchRunAnalysis> {
  const res = await fetch(`${API_BASE}/api/bench/runs/${encodeURIComponent(filename)}/analysis`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(`Bench analysis failed: ${res.status}`);
  return res.json() as Promise<BenchRunAnalysis>;
}

export async function fetchReceiptShareToken(requestId: string): Promise<string> {
  const res = await fetch(`${API_BASE}/api/receipts/${encodeURIComponent(requestId)}/share`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(`Share link generation failed: ${res.status}`);
  const data = (await res.json()) as { share_token: string };
  return data.share_token;
}

export async function fetchReceiptById(requestId: string, token?: string): Promise<RouteResponse> {
  const qs = token ? `?token=${encodeURIComponent(token)}` : "";
  const res = await fetch(`${API_BASE}/api/receipts/${encodeURIComponent(requestId)}${qs}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(`Receipt lookup failed: ${res.status}`);
  return res.json() as Promise<RouteResponse>;
}

export async function triggerLiveBench(
  systemId: string,
  maxQueries = 5
): Promise<BenchmarkRunSummary> {
  const res = await fetch(`${API_BASE}/api/bench/run`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ system_id: systemId, split: "val", max_queries: maxQueries }),
  });
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(`Live bench failed (${res.status}): ${msg}`);
  }
  return res.json() as Promise<BenchmarkRunSummary>;
}

export async function uploadMediaFile(file: File): Promise<{
  filename: string;
  modality: "image" | "audio";
  size_bytes: number;
  extracted_text: string;
}> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/upload`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json();
}
