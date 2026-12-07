import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Mic,
  Play,
  Send,
  ThumbsDown,
  ThumbsUp,
  Upload,
} from "lucide-react";
import { FOUR_DEMO_QUERIES, PERSONAS, PERSONA_PACKS } from "../data/demoPacks";
import {
  fetchReceiptById,
  routeQuery,
  submitFeedback,
  subscribeToStream,
  uploadMediaFile,
  type EngineStatus,
} from "../lib/api";
import type { DAGNode, NodeResult, PolicyDial, RouteResponse, SSENodeEvent } from "../types/generated";
import { ConfidenceGauge } from "../components/ConfidenceGauge";
import { DagFlow } from "../components/DagFlow";
import { ReceiptDrawer } from "../components/ReceiptDrawer";

interface LiveConsolePageProps {
  policy: PolicyDial;
  presenterMode: boolean;
  engineStatus?: EngineStatus;
}

function renderAnswerText(text: string) {
  return text.split("\n").map((line, lineIdx) => {
    const parts = line.split(/(\*\*[^*]+\*\*)/g);
    return (
      <span key={lineIdx}>
        {parts.map((part, i) =>
          part.startsWith("**") && part.endsWith("**") && part.length > 4 ? (
            <strong key={i} className="font-semibold text-[var(--text-primary)]">
              {part.slice(2, -2)}
            </strong>
          ) : (
            part
          )
        )}
        {lineIdx < text.split("\n").length - 1 ? "\n" : null}
      </span>
    );
  });
}

export function LiveConsolePage({ policy, presenterMode, engineStatus }: LiveConsolePageProps) {
  const [query, setQuery] = useState("");
  const [persona, setPersona] = useState<"helpdesk" | "student" | "triage">("helpdesk");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<RouteResponse | null>(null);
  const [liveEvents, setLiveEvents] = useState<SSENodeEvent[]>([]);
  const [activeNodes, setActiveNodes] = useState<string[]>([]);
  const [feedbackSent, setFeedbackSent] = useState<"up" | "down" | null>(null);
  const [uploadNote, setUploadNote] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [replayMode, setReplayMode] = useState(false);
  const [replayFallbackNote, setReplayFallbackNote] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const rid = params.get("receipt");
    if (!rid) return;
    const token = params.get("token") ?? undefined;
    fetchReceiptById(rid, token)
      .then((res) => {
        setQuery(res.receipt.query);
        setResponse(res);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load shared receipt");
      });
  }, []);

  const runQuery = async (textToRun: string, selectedPersona = persona) => {
    const trimmed = textToRun.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setReplayFallbackNote(null);
    setResponse(null);
    setLiveEvents([]);
    setActiveNodes([]);
    setFeedbackSent(null);

    const reqId =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : undefined;
    const unsubscribe =
      replayMode || !reqId
        ? () => {}
        : subscribeToStream(reqId, (ev) => {
          setLiveEvents((prev) => [...prev, ev]);
          if (ev.event_type === "node_start" && ev.node_id) {
            setActiveNodes((prev) => [...new Set([...prev, ev.node_id!])]);
          } else if (
            (ev.event_type === "node_complete" || ev.event_type === "node_error") &&
            ev.node_id
          ) {
            setActiveNodes((prev) => prev.filter((id) => id !== ev.node_id));
          }
        });

    try {
      const res = await routeQuery({
        query: trimmed,
        request_id: reqId,
        policy,
        persona: selectedPersona,
        replay: replayMode,
      });
      if (!replayMode && res.receipt.flags.includes("provider_unavailable") && !res.receipt.flags.includes("replayed")) {
        const replayId =
          typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
            ? crypto.randomUUID()
            : undefined;
        const fallback = await routeQuery({
          query: trimmed,
          request_id: replayId,
          policy,
          persona: selectedPersona,
          replay: true,
        });
        setReplayFallbackNote(
          "Live providers unavailable or rate-limited — displaying Replay: stored real runs."
        );
        setResponse(fallback);
      } else {
        if (res.receipt.flags.includes("provider_unavailable")) {
          setReplayFallbackNote(
            "Live providers unavailable or rate-limited — displaying Replay: stored real runs."
          );
        }
        setResponse(res);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Request failed";
      const isAuthOrValidation =
        msg.includes("(401)") || msg.includes("(400)") || msg.includes("(413)") || msg.includes("(409)");
      if (!replayMode && !isAuthOrValidation) {
        try {
          const replayId =
            typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
              ? crypto.randomUUID()
              : undefined;
          const fallback = await routeQuery({
            query: trimmed,
            request_id: replayId,
            policy,
            persona: selectedPersona,
            replay: true,
          });
          setReplayFallbackNote(
            "Live providers unavailable or rate-limited — displaying Replay: stored real runs."
          );
          setResponse(fallback);
          return;
        } catch {
          // Fall through to surface original error if Replay also fails
        }
      }
      setError(msg);
    } finally {
      setLoading(false);
      setActiveNodes([]);
      setTimeout(unsubscribe, 500);
    }
  };

  const handleRun4Demos = async () => {
    for (const item of FOUR_DEMO_QUERIES) {
      setQuery(item.query);
      setPersona(item.persona);
      await runQuery(item.query, item.persona);
    }
  };

  const handleUpload = async (file: File) => {
    setUploading(true);
    setError(null);
    try {
      const up = await uploadMediaFile(file);
      const txt = up.extracted_text.trim();
      const isStatusOnly =
        !txt ||
        txt.startsWith("[STT ") ||
        txt.startsWith("[OCR ") ||
        txt.startsWith("[Audio ") ||
        txt.startsWith("[Empty ");
      if (isStatusOnly) {
        setUploadNote(`${up.filename} (${up.modality}): ${txt || "No text detected"}`);
      } else {
        setUploadNote(`Extracted from ${up.filename} (${up.modality}): ${txt}`);
        setQuery((prev) => (prev ? `${prev}\n\n[Attachment text]: ${txt}` : txt));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleFeedback = async (rating: "up" | "down") => {
    if (!response) return;
    try {
      await submitFeedback(response.request_id, rating);
      setFeedbackSent(rating);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record feedback");
    }
  };

  const latestPlan = response?.receipt.plans[response.receipt.plans.length - 1];
  const latestNodes: DAGNode[] = latestPlan?.nodes ?? [];
  const nodeResults: NodeResult[] = response?.receipt.node_results ?? [];
  const signals = response?.receipt.plans[0]?.signals;
  const hasEscalation = (response?.receipt.escalations.length ?? 0) > 0;
  const isAbstained = response?.receipt.flags.includes("abstained") ?? false;

  const operationalSummary = response
    ? `Routed via ${latestPlan?.template_id ?? response.model} (${
        response.receipt.totals.nodes_executed || latestNodes.length
      } nodes), ${response.receipt.totals.latency_ms.toFixed(0)} ms, shadow cost $${response.receipt.totals.shadow_cost.toFixed(
        6
      )}, confidence ${
        response.receipt.confidence
          ? (response.receipt.confidence.final * 100).toFixed(0) + "%"
          : "--"
      }.`
    : null;

  return (
    <div className="space-y-4">
      {/* Asymmetric Instrument Deck: Command Left (5 cols) | Hero DAG + Telemetry Right (7 cols) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left: Command & Preset Deck */}
        <section
          aria-label="Prompt command console"
          className="min-w-0 space-y-3 lg:col-span-5"
        >
          <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-3.5">
            <div className="mb-2 flex items-center justify-between">
              <label
                htmlFor="prompt-composer"
                className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]"
              >
                Prompt Input
              </label>
              <span className="font-mono text-[11px] text-[var(--text-muted)]">
                policy bias={policy.quality_bias.toFixed(2)} · Ctrl+Enter
              </span>
            </div>

            <textarea
              id="prompt-composer"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
                  runQuery(query);
                }
              }}
              rows={presenterMode ? 4 : 3}
              placeholder="Enter prompt or pick a sample below..."
              className={`w-full resize-none rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-2.5 text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:border-amber-400 focus:outline-none ${
                presenterMode ? "text-base" : "text-sm"
              }`}
            />

            {uploadNote && (
              <div className="mt-2 rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-2.5 py-1.5 font-mono text-xs text-amber-300">
                {uploadNote}
              </div>
            )}

            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-[var(--border-hairline)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]">
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{uploading ? "Reading..." : "OCR"}</span>
                  <input
                    type="file"
                    disabled={uploading}
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])}
                  />
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1 rounded border border-[var(--border-hairline)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]">
                  <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{uploading ? "Reading..." : "STT"}</span>
                  <input
                    type="file"
                    disabled={uploading}
                    accept="audio/*"
                    className="hidden"
                    onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])}
                  />
                </label>
                <button
                  type="button"
                  aria-pressed={replayMode}
                  onClick={() => setReplayMode((v) => !v)}
                  className={`inline-flex items-center rounded border px-2.5 py-1.5 font-mono text-[11px] transition-colors ${
                    replayMode
                      ? "border-amber-500/70 bg-amber-500/15 text-amber-300"
                      : "border-[var(--border-hairline)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                  }`}
                  title="Replay real recorded benchmark runs from /bench/results (offline demo mode)"
                >
                  {replayMode ? "REPLAY: ON" : "Replay Stored"}
                </button>
              </div>

              <button
                type="button"
                disabled={loading || !query.trim()}
                onClick={() => runQuery(query)}
                className="inline-flex items-center gap-1.5 rounded bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-[#111214] hover:bg-amber-400 disabled:opacity-45"
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                {loading ? "Routing..." : "Route Request"}
              </button>
            </div>
            {loading && engineStatus === "waking" && (
              <div className="mt-2 font-mono text-[11px] text-amber-300">
                Cloud free-tier engine is waking up (~30–50s on first request)...
              </div>
            )}
          </div>

          {/* Workload Presets & 4-Tier Sweep (compact instrument selector) */}
          {!presenterMode && (
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap gap-1" role="tablist" aria-label="Workload profiles">
                  {PERSONAS.map((p) => {
                    const active = persona === p.id;
                    return (
                      <button
                        key={p.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        onClick={() => setPersona(p.id)}
                        className={`rounded border px-2 py-1 text-xs font-medium transition-colors ${
                          active
                            ? "border-amber-500/60 bg-amber-500/15 text-amber-300"
                            : "border-[var(--border-hairline)] bg-[var(--bg-inset)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        {p.name}
                      </button>
                    );
                  })}
                </div>

                <button
                  type="button"
                  disabled={loading}
                  onClick={handleRun4Demos}
                  className="inline-flex items-center gap-1 rounded border border-[var(--border-strong)] bg-[var(--bg-inset)] px-2 py-1 font-mono text-[11px] text-[var(--text-secondary)] hover:border-amber-500/60 hover:text-amber-300 disabled:opacity-45"
                >
                  <Play className="h-3 w-3" aria-hidden="true" />
                  Run 4-Tier Sweep
                </button>
              </div>

              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {PERSONA_PACKS[persona].map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    disabled={loading}
                    onClick={() => {
                      setPersona(persona);
                      setQuery(item.query);
                      runQuery(item.query, persona);
                    }}
                    className="inline-flex items-center gap-1.5 rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-2 py-1 text-xs text-[var(--text-primary)] hover:border-amber-500/50 disabled:opacity-45"
                  >
                    <span className="font-mono text-[10px] text-amber-300">{item.tierHint}</span>
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>

              <div className="mt-2.5 border-t border-[var(--border-hairline)] pt-2">
                <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                  Quick Benchmark Scenarios (Stored Test Prompts)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {FOUR_DEMO_QUERIES.map((dq) => (
                    <button
                      key={dq.id}
                      type="button"
                      disabled={loading}
                      onClick={() => {
                        setQuery(dq.query);
                        setPersona(dq.persona);
                        runQuery(dq.query, dq.persona);
                      }}
                      className="rounded border border-[var(--border-hairline)] px-2 py-0.5 font-mono text-[11px] text-[var(--text-secondary)] hover:border-amber-500/50 hover:text-[var(--text-primary)] disabled:opacity-45"
                    >
                      {dq.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {replayFallbackNote && (
            <div
              role="status"
              className="rounded border border-amber-500/60 bg-amber-500/15 p-3 text-xs text-amber-200"
            >
              {replayFallbackNote}
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="rounded border border-orange-500/50 bg-orange-500/10 p-3 text-xs text-orange-200"
            >
              {error}
            </div>
          )}

          {/* Answer Panel */}
          {response && (
            <div
              className={`rounded border p-3.5 ${
                isAbstained
                  ? "border-orange-500/50 bg-orange-500/10"
                  : "border-[var(--border-hairline)] bg-[var(--bg-panel)]"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {isAbstained && (
                    <AlertTriangle className="h-4 w-4 text-orange-400" aria-hidden="true" />
                  )}
                  <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    {isAbstained ? "Safe Abstention" : `Output · ${response.model}`}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    aria-label="Positive feedback"
                    onClick={() => handleFeedback("up")}
                    className={`rounded p-1 hover:bg-[var(--bg-hover)] ${
                      feedbackSent === "up" ? "text-teal-300" : "text-[var(--text-muted)]"
                    }`}
                    title="Good route and output (updates bandit)"
                  >
                    <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    aria-label="Negative feedback"
                    onClick={() => handleFeedback("down")}
                    className={`rounded p-1 hover:bg-[var(--bg-hover)] ${
                      feedbackSent === "down" ? "text-orange-400" : "text-[var(--text-muted)]"
                    }`}
                    title="Poor route or output (updates bandit)"
                  >
                    <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>

              {operationalSummary && (
                <div className="mt-1.5 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                  {operationalSummary}
                </div>
              )}

              <div
                className={`mt-2.5 max-h-72 overflow-y-auto whitespace-pre-wrap pr-1 leading-relaxed text-[var(--text-primary)] ${
                  presenterMode ? "text-base" : "text-sm"
                }`}
              >
                {renderAnswerText(response.answer)}
              </div>
            </div>
          )}
        </section>

        {/* Right: Hero Pathway DAG + Telemetry */}
        <section
          aria-label="Execution pathway graph and confidence telemetry"
          className="min-w-0 space-y-3 lg:col-span-7"
        >
          <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-3.5">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                  Execution Pathway DAG
                </h1>
                {latestPlan && (
                  <span className="rounded-sm border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[11px] text-amber-300">
                    {latestPlan.template_id}
                  </span>
                )}
                {response?.receipt.flags.includes("replayed") && (
                  <span className="rounded-sm border border-amber-500/60 bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-amber-300">
                    Replay: stored real runs
                  </span>
                )}
              </div>

              {signals && (
                <div className="flex flex-wrap gap-1.5 font-mono text-[11px] tabular-nums">
                  <span className="rounded-sm border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-1.5 py-0.5 text-[var(--text-secondary)]">
                    diff={signals.difficulty.toFixed(2)}
                  </span>
                  <span
                    className={`rounded-sm border px-1.5 py-0.5 ${
                      signals.risk === "high"
                        ? "border-orange-500/50 bg-orange-500/15 text-orange-300"
                        : signals.risk === "med"
                        ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                        : "border-teal-500/40 bg-teal-500/10 text-teal-300"
                    }`}
                  >
                    risk={signals.risk}
                  </span>
                  <span className="rounded-sm border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-1.5 py-0.5 text-[var(--text-secondary)]">
                    p_rag={signals.p_retrieval.toFixed(2)}
                  </span>
                  <span className="rounded-sm border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-1.5 py-0.5 text-[var(--text-secondary)]">
                    p_tool={signals.p_tool.toFixed(2)}
                  </span>
                </div>
              )}
            </div>

            <DagFlow
              nodes={latestNodes}
              results={nodeResults}
              activeNodeIds={activeNodes}
              isReplayed={response?.receipt.flags.includes("replayed")}
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <ConfidenceGauge confidence={response?.receipt.confidence ?? null} />

            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-3.5">
              <div className="font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--text-secondary)]">
                VoC Controller &amp; Event Log
              </div>
              {hasEscalation ? (
                <div className="mt-2 flex items-start gap-2 rounded border border-orange-500/40 bg-orange-500/10 p-2.5 text-xs text-orange-200">
                  <ArrowUpRight className="mt-0.5 h-4 w-4 shrink-0 text-orange-400" aria-hidden="true" />
                  <div>
                    <div className="font-medium">Escalated Pathway</div>
                    <div className="mt-0.5 font-mono text-[11px]">
                      {response?.receipt.escalations[0]?.from_template} -&gt;{" "}
                      {response?.receipt.escalations[0]?.to_template}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="mt-2 font-mono text-[11px] text-[var(--text-muted)]">
                  {response ? "No escalation triggered (terminal confidence sufficient)." : "Idle."}
                </div>
              )}

              {!presenterMode && liveEvents.length > 0 && (
                <div className="mt-2 max-h-24 overflow-y-auto rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-2 font-mono text-[11px] tabular-nums text-[var(--text-secondary)]">
                  {liveEvents.map((ev, i) => (
                    <div key={i}>
                      [{ev.event_type}] {ev.node_id ?? ""}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>
      </div>

      {/* Full-Width Route Receipt */}
      <ReceiptDrawer receipt={response?.receipt ?? null} />
    </div>
  );
}
