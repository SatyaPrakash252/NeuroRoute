import { useEffect, useState } from "react";
import { Check, Copy, Plug, Send } from "lucide-react";
import { fetchHealth, gatewayChatCompletion, type HealthResponse } from "../lib/api";

const RUNTIME_API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";
const SNIPPET_ORIGIN =
  typeof window !== "undefined" ? window.location.origin : "http://localhost:5173";
const GATEWAY_ORIGIN = RUNTIME_API_BASE || SNIPPET_ORIGIN;

interface GatewayPageProps {
  wakeEpoch?: number;
}

export function GatewayPage({ wakeEpoch = 0 }: GatewayPageProps) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [prompt, setPrompt] = useState("What is 144 divided by 12?");
  const [reply, setReply] = useState<string | null>(null);
  const [headers, setHeaders] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [replayNotice, setReplayNotice] = useState<string | null>(null);
  const [copiedTab, setCopiedTab] = useState<string | null>(null);

  useEffect(() => {
    setReplayNotice(null);
    fetchHealth(6000)
      .then(setHealth)
      .catch(() => {
        setHealth(null);
        setReplayNotice("Cloud engine is waking or restarting on free tier — Playground uses stored Replay traces automatically.");
      });
  }, [wakeEpoch]);

  const escapedPrompt = JSON.stringify(prompt);
  const pythonSnippet = `from openai import OpenAI

client = OpenAI(
    base_url="${GATEWAY_ORIGIN}/v1",
    api_key="neuroroute-demo",
)

resp = client.chat.completions.create(
    model="neuroroute-auto",
    messages=[{"role": "user", "content": ${escapedPrompt}}],
)
print(resp.choices[0].message.content)`;

  const curlSnippet = `curl -i ${GATEWAY_ORIGIN}/v1/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '{"model":"neuroroute-auto","messages":[{"role":"user","content":${escapedPrompt}}]}'`;

  const runPlayground = async () => {
    setLoading(true);
    setError(null);
    setReply(null);
    setHeaders({});
    try {
      const result = await gatewayChatCompletion(prompt);
      setHeaders(result.headers);
      setReply(result.reply);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setLoading(false);
    }
  };

  const copy = (id: string, text: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    setCopiedTab(id);
    setTimeout(() => setCopiedTab(null), 1500);
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="min-w-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-mono font-semibold uppercase tracking-wider text-amber-300">
              Python OpenAI SDK Client
            </span>
            <button
              type="button"
              onClick={() => copy("py", pythonSnippet)}
              className="inline-flex items-center gap-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              {copiedTab === "py" ? (
                <Check className="h-3.5 w-3.5 text-teal-400" aria-hidden="true" />
              ) : (
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Copy
            </button>
          </div>
          <pre className="whitespace-pre-wrap break-words rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-3 font-mono text-xs text-[var(--text-primary)]">
            {pythonSnippet}
          </pre>
        </div>

        <div className="min-w-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-mono font-semibold uppercase tracking-wider text-amber-300">
              cURL (/v1/chat/completions)
            </span>
            <button
              type="button"
              onClick={() => copy("curl", curlSnippet)}
              className="inline-flex items-center gap-1 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              {copiedTab === "curl" ? (
                <Check className="h-3.5 w-3.5 text-teal-400" aria-hidden="true" />
              ) : (
                <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Copy
            </button>
          </div>
          <pre className="whitespace-pre-wrap break-words rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-3 font-mono text-xs text-[var(--text-primary)]">
            {curlSnippet}
          </pre>
        </div>
      </div>

      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
          <Plug className="h-4 w-4 text-amber-400" aria-hidden="true" />
          OpenAI-Compatible Gateway Playground
        </div>
        <div className="mt-3 flex flex-col gap-2.5 sm:flex-row">
          <input
            type="text"
            aria-label="Gateway playground prompt"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            className="flex-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-3 py-2 text-sm text-[var(--text-primary)] focus:border-amber-400 focus:outline-none"
          />
          <button
            type="button"
            disabled={loading}
            onClick={runPlayground}
            className="inline-flex items-center justify-center gap-1.5 rounded bg-amber-500 px-4 py-2 text-xs font-semibold text-[#111214] hover:bg-amber-400 disabled:opacity-45"
          >
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            {loading ? "Sending..." : "Send"}
          </button>
        </div>
        {error && (
          <div role="alert" className="mt-3 rounded border border-orange-500/50 bg-orange-500/10 p-3 text-xs text-orange-200">
            {error}
          </div>
        )}
        {reply && (
          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-3 text-sm text-[var(--text-primary)]">
              {reply}
            </div>
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-3 font-mono text-xs tabular-nums text-teal-300">
              <div className="mb-1 text-[var(--text-secondary)]">X-NeuroRoute-* Response Headers:</div>
              {Object.entries(headers).map(([k, v]) => (
                <div key={k}>
                  {k}: {v}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="mb-3 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
          Provider Key Pool &amp; Circuit Breakers
        </div>
        {replayNotice ? (
          <div className="space-y-2">
            <div className="text-xs text-amber-300">{replayNotice}</div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {["groq", "google_ai", "openrouter"].map((name) => (
                <div
                  key={name}
                  className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-3 font-mono text-xs tabular-nums"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[var(--text-primary)]">{name}</span>
                    <span className="text-amber-300">REPLAY READY</span>
                  </div>
                  <div className="mt-1 text-[var(--text-muted)]">waking free-tier container</div>
                </div>
              ))}
            </div>
          </div>
        ) : !health ? (
          <div className="text-xs text-[var(--text-secondary)]">Checking provider pool status...</div>
        ) : health.providers.length === 0 ? (
          <div className="text-xs text-amber-300">
            No live provider API keys configured in <code>.env</code>. Add keys for Google AI Studio, Groq, or OpenRouter.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {health.providers.map((p) => (
              <div
                key={p.name}
                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-3 font-mono text-xs tabular-nums"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[var(--text-primary)]">{p.name}</span>
                  <span className={p.healthy ? "text-teal-300" : "text-orange-400"}>
                    {p.circuit_open ? "CIRCUIT OPEN" : p.healthy ? "HEALTHY" : "DEGRADED"}
                  </span>
                </div>
                <div className="mt-1 text-[var(--text-muted)]">
                  reqs: {p.requests_today} · tokens: {p.tokens_today}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
