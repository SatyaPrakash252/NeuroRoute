import { useEffect, useState } from "react";
import { Check, Copy, Plug, Send } from "lucide-react";
import { authHeaders, fetchHealth, type HealthResponse } from "../lib/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || window.location.origin;

export function GatewayPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [prompt, setPrompt] = useState("Explain why circuit breakers matter in 1 sentence.");
  const [reply, setReply] = useState<string | null>(null);
  const [headers, setHeaders] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [copiedTab, setCopiedTab] = useState<string | null>(null);

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch((err) => setHealthError(err instanceof Error ? err.message : "Health check failed"));
  }, []);

  const escapedPrompt = JSON.stringify(prompt);
  const pythonSnippet = `from openai import OpenAI

client = OpenAI(
    base_url="${API_BASE}/v1",
    api_key="neuroroute-demo",
)

resp = client.chat.completions.create(
    model="neuroroute-auto",
    messages=[{"role": "user", "content": ${escapedPrompt}}],
)
print(resp.choices[0].message.content)`;

  const curlSnippet = `curl -i ${API_BASE}/v1/chat/completions \\
  -H "Content-Type: application/json" \\
  -d '{"model":"neuroroute-auto","messages":[{"role":"user","content":${escapedPrompt}}]}'`;

  const runPlayground = async () => {
    setLoading(true);
    setError(null);
    setReply(null);
    setHeaders({});
    try {
      const res = await fetch("/v1/chat/completions", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          model: "neuroroute-auto",
          messages: [{ role: "user", content: prompt }],
        }),
      });
      const h: Record<string, string> = {};
      res.headers.forEach((v, k) => {
        if (k.toLowerCase().startsWith("x-neuroroute")) h[k] = v;
      });
      setHeaders(h);
      if (!res.ok) {
        const errText = await res.text();
        setError(`Gateway request failed (${res.status}): ${errText}`);
        return;
      }
      const data = await res.json();
      setReply(data.choices?.[0]?.message?.content ?? JSON.stringify(data));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setLoading(false);
    }
  };

  const copy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedTab(id);
    setTimeout(() => setCopiedTab(null), 1500);
  };

  return (
    <div className="space-y-6">
      {/* Code Snippets */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-semibold text-sky-400">Drop-in Python OpenAI SDK</span>
            <button
              type="button"
              onClick={() => copy("py", pythonSnippet)}
              className="inline-flex items-center gap-1 text-slate-400 hover:text-slate-200"
            >
              {copiedTab === "py" ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              Copy
            </button>
          </div>
          <pre className="overflow-x-auto rounded bg-[#090b10] p-3 font-mono text-xs text-slate-300">
            {pythonSnippet}
          </pre>
        </div>

        <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-semibold text-sky-400">cURL (/v1/chat/completions)</span>
            <button
              type="button"
              onClick={() => copy("curl", curlSnippet)}
              className="inline-flex items-center gap-1 text-slate-400 hover:text-slate-200"
            >
              {copiedTab === "curl" ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              Copy
            </button>
          </div>
          <pre className="overflow-x-auto rounded bg-[#090b10] p-3 font-mono text-xs text-slate-300">
            {curlSnippet}
          </pre>
        </div>
      </div>

      {/* Live Playground */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
          <Plug className="h-4 w-4" />
          OpenAI-Compatible Gateway Playground
        </div>
        <div className="mt-3 flex gap-3">
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            className="flex-1 rounded-lg border border-slate-800 bg-[#090b10] px-3 py-2 text-sm text-slate-100"
          />
          <button
            type="button"
            disabled={loading}
            onClick={runPlayground}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </div>
        {error && (
          <div className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
            {error}
          </div>
        )}
        {reply && (
          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded bg-[#090b10] p-3 text-sm text-slate-200">{reply}</div>
            <div className="rounded bg-[#090b10] p-3 font-mono text-xs text-emerald-300">
              <div className="mb-1 text-slate-400">X-NeuroRoute-* Response Headers:</div>
              {Object.entries(headers).map(([k, v]) => (
                <div key={k}>
                  {k}: {v}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Provider Health */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
        <div className="mb-3 text-xs font-semibold uppercase text-slate-400">
          Provider Key Pool &amp; Circuit Breakers
        </div>
        {healthError ? (
          <div className="text-xs text-rose-300">{healthError}</div>
        ) : !health ? (
          <div className="text-xs text-slate-400">Checking provider pool status...</div>
        ) : health.providers.length === 0 ? (
          <div className="text-xs text-amber-300">
            No live provider API keys configured in <code>.env</code> yet. Add keys for Google AI Studio, Groq, or OpenRouter.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {health.providers.map((p) => (
              <div key={p.name} className="rounded-lg bg-[#090b10] p-3 font-mono text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-200">{p.name}</span>
                  <span className={p.healthy ? "text-emerald-400" : "text-rose-400"}>
                    {p.circuit_open ? "CIRCUIT OPEN" : p.healthy ? "HEALTHY" : "DEGRADED"}
                  </span>
                </div>
                <div className="mt-1 text-slate-400">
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
