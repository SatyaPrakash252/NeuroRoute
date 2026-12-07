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

export type EngineStatus = "checking" | "online" | "waking" | "offline";

export async function parseHttpError(res: Response, fallbackPrefix: string): Promise<string> {
  const raw = await res.text().catch(() => "");
  let detail = "";
  try {
    const parsed = JSON.parse(raw) as { detail?: string };
    if (parsed.detail) detail = parsed.detail;
  } catch {
    const trimmed = raw.trim();
    if (trimmed && !trimmed.startsWith("<!") && !trimmed.startsWith("<html")) {
      detail = trimmed.slice(0, 240);
    }
  }
  if (res.status === 429) {
    return `Provider/demo rate limit reached (429)${detail ? `: ${detail}` : ""}. Use Replay Stored or retry shortly.`;
  }
  if (res.status === 502 || res.status === 503) {
    return `Cloud engine is waking up or restarting (HTTP ${res.status}). Retry in a few seconds or use Replay Stored.`;
  }
  if (res.status === 504 || res.status === 408) {
    return `Request timed out (HTTP ${res.status})${detail ? `: ${detail}` : ""}. Retry or use Replay Stored.`;
  }
  return `${fallbackPrefix} (${res.status})${detail ? `: ${detail}` : ""}`;
}

async function fetchWithTimeout(
  url: string,
  init: RequestInit = {},
  timeoutMs = 60000
): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: ctrl.signal });
  } catch (err) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error("Request timed out — cloud engine may be waking up. Retry or use Replay Stored.");
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

async function fetchJsonGet<T>(
  path: string,
  errorLabel: string,
  attempts = 3,
  timeoutMs = 20000
): Promise<T> {
  let lastError: Error | null = null;
  for (let i = 0; i < attempts; i++) {
    try {
      const res = await fetchWithTimeout(`${API_BASE}${path}`, { headers: authHeaders() }, timeoutMs);
      if (res.ok) {
        return (await res.json()) as T;
      }
      const msg = await parseHttpError(res, errorLabel);
      lastError = new Error(msg);
      if (res.status !== 502 && res.status !== 503 && res.status !== 504) {
        throw lastError;
      }
    } catch (err) {
      lastError = err instanceof Error ? err : new Error(errorLabel);
      const isAuthOrClient = /\(40[0-9]\)|\(413\)|\(404\)/.test(lastError.message);
      if (isAuthOrClient) throw lastError;
    }
    if (i < attempts - 1) {
      await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
    }
  }
  throw lastError ?? new Error(errorLabel);
}

export async function fetchHealth(timeoutMs = 15000): Promise<HealthResponse> {
  const res = await fetchWithTimeout(`${API_BASE}/health`, {}, timeoutMs);
  if (!res.ok) throw new Error(await parseHttpError(res, "Health check failed"));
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
  const res = await fetchWithTimeout(
    `${API_BASE}/api/route`,
    {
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
    },
    75000
  );
  if (!res.ok) {
    throw new Error(await parseHttpError(res, "Route request failed"));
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
  const res = await fetchWithTimeout(`${API_BASE}/api/feedback`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ request_id: requestId, rating }),
  });
  if (!res.ok) throw new Error(await parseHttpError(res, "Feedback failed"));
}

export async function updatePolicy(policy: PolicyDial): Promise<PolicyDial> {
  const res = await fetchWithTimeout(`${API_BASE}/api/policy`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(policy),
  });
  if (!res.ok) throw new Error(await parseHttpError(res, "Policy update failed"));
  const data = (await res.json()) as { policy: PolicyDial };
  return data.policy;
}

export async function fetchRouterState(): Promise<RouterStateResponse> {
  return fetchJsonGet<RouterStateResponse>("/api/router/state", "Router state failed");
}

export async function fetchBenchRuns(): Promise<BenchmarkRunSummary[]> {
  return fetchJsonGet<BenchmarkRunSummary[]>("/api/bench/runs", "Bench runs failed");
}

export async function fetchBenchRunDetail(filename: string): Promise<Record<string, unknown>> {
  return fetchJsonGet<Record<string, unknown>>(
    `/api/bench/runs/${encodeURIComponent(filename)}`,
    "Bench detail failed"
  );
}

export async function fetchBenchRunAnalysis(filename: string): Promise<BenchRunAnalysis> {
  return fetchJsonGet<BenchRunAnalysis>(
    `/api/bench/runs/${encodeURIComponent(filename)}/analysis`,
    "Bench analysis failed"
  );
}

export async function fetchReceiptShareToken(requestId: string): Promise<string> {
  const res = await fetchWithTimeout(`${API_BASE}/api/receipts/${encodeURIComponent(requestId)}/share`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(await parseHttpError(res, "Share link generation failed"));
  const data = (await res.json()) as { share_token: string };
  return data.share_token;
}

export async function fetchReceiptById(requestId: string, token?: string): Promise<RouteResponse> {
  const qs = token ? `?token=${encodeURIComponent(token)}` : "";
  return fetchJsonGet<RouteResponse>(
    `/api/receipts/${encodeURIComponent(requestId)}${qs}`,
    "Receipt lookup failed"
  );
}

export async function triggerLiveBench(
  systemId: string,
  maxQueries = 5
): Promise<BenchmarkRunSummary> {
  const res = await fetchWithTimeout(
    `${API_BASE}/api/bench/run`,
    {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ system_id: systemId, split: "val", max_queries: maxQueries }),
    },
    90000
  );
  if (!res.ok) {
    throw new Error(await parseHttpError(res, "Live bench failed"));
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
  const res = await fetchWithTimeout(`${API_BASE}/api/upload`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) throw new Error(await parseHttpError(res, "Upload failed"));
  return res.json();
}
