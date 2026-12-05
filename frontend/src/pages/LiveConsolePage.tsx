import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Mic,
  Play,
  Send,
  Sparkles,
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
} from "../lib/api";
import type { DAGNode, NodeResult, PolicyDial, RouteResponse, SSENodeEvent } from "../types/generated";
import { ConfidenceGauge } from "../components/ConfidenceGauge";
import { DagFlow } from "../components/DagFlow";
import { ReceiptDrawer } from "../components/ReceiptDrawer";

interface LiveConsolePageProps {
  policy: PolicyDial;
  presenterMode: boolean;
}

export function LiveConsolePage({ policy, presenterMode }: LiveConsolePageProps) {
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

  useEffect(() => {
    const rid = new URLSearchParams(window.location.search).get("receipt");
    if (!rid) return;
    fetchReceiptById(rid)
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
    setResponse(null);
    setLiveEvents([]);
    setActiveNodes([]);
    setFeedbackSent(null);

    const reqId = `ui_${Date.now().toString(36)}`;
    const unsubscribe = replayMode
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
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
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

  const latestNodes: DAGNode[] =
    response?.receipt.plans[response.receipt.plans.length - 1]?.nodes ?? [];
  const nodeResults: NodeResult[] = response?.receipt.node_results ?? [];
  const signals = response?.receipt.plans[0]?.signals;
  const hasEscalation = (response?.receipt.escalations.length ?? 0) > 0;
  const isAbstained = response?.receipt.flags.includes("abstained") ?? false;

  return (
    <div className="space-y-6">
      {/* 10-second First Run Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-3">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold text-sky-300">
            <Sparkles className="h-4 w-4" />
            10-Second Quick Demo
          </div>
          <p className="text-xs text-slate-300">
            Watch NeuroRoute adapt across Easy (T1), Exact Math (T0), Multi-Hop RAG (T2), and High-Risk Medical (T3/T4 Verify).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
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
              className="rounded-lg border border-slate-700 bg-[#10141f] px-2.5 py-1.5 text-xs text-slate-200 hover:border-sky-400 disabled:opacity-50"
            >
              {dq.label}
            </button>
          ))}
          <button
            type="button"
            disabled={loading}
            onClick={handleRun4Demos}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Try 4 Demo Queries
          </button>
        </div>
      </div>

      {/* Persona Query Packs */}
      {!presenterMode && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {PERSONAS.map((p) => (
            <div
              key={p.id}
              onClick={() => setPersona(p.id)}
              className={`cursor-pointer rounded-xl border p-3 transition ${
                persona === p.id
                  ? "border-sky-400 bg-[#131a29]"
                  : "border-[#1f2738] bg-[#10141f] hover:border-slate-700"
              }`}
            >
              <div className="text-sm font-semibold text-slate-100">{p.name}</div>
              <div className="mt-0.5 text-xs text-slate-400">{p.subtitle}</div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {PERSONA_PACKS[p.id].map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setPersona(p.id);
                      setQuery(item.query);
                      runQuery(item.query, p.id);
                    }}
                    className="rounded bg-slate-800/80 px-2 py-0.5 text-[11px] text-sky-300 hover:bg-slate-700"
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Query Composer */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
        <textarea
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
              runQuery(query);
            }
          }}
          rows={presenterMode ? 3 : 2}
          placeholder="Ask anything... (Ctrl+Enter to route)"
          className={`w-full resize-none rounded-lg border border-slate-800 bg-[#090b10] p-3 text-slate-100 placeholder-slate-500 focus:border-sky-400 focus:outline-none ${
            presenterMode ? "text-lg" : "text-sm"
          }`}
        />
        {uploadNote && (
          <div className="mt-2 rounded bg-slate-800/70 px-3 py-1.5 font-mono text-xs text-sky-300">
            {uploadNote}
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800">
              <Upload className="h-3.5 w-3.5" />
              {uploading ? "Extracting..." : "Image OCR"}
              <input
                type="file"
                disabled={uploading}
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])}
              />
            </label>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800">
              <Mic className="h-3.5 w-3.5" />
              {uploading ? "Transcribing..." : "Audio STT"}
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
              onClick={() => setReplayMode((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs transition ${
                replayMode
                  ? "border-amber-400 bg-amber-500/15 text-amber-300"
                  : "border-slate-700 text-slate-300 hover:bg-slate-800"
              }`}
              title="Replay real stored runs from /bench/results (offline/zero-quota demo mode)"
            >
              {replayMode ? "Replay Mode: ON" : "Replay Stored Run"}
            </button>
          </div>
          <button
            type="button"
            disabled={loading || !query.trim()}
            onClick={() => runQuery(query)}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {loading ? "Routing & Executing..." : "Route Request"}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error}
        </div>
      )}

      {/* Complexity Signals + Live DAG + Confidence */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Live Execution Pathway DAG
              </h2>
              {response?.receipt.flags.includes("replayed") && (
                <span className="rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
                  REPLAYED
                </span>
              )}
            </div>
            {signals && (
              <div className="flex flex-wrap gap-2 font-mono text-[11px]">
                <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                  diff={signals.difficulty.toFixed(2)}
                </span>
                <span
                  className={`rounded px-2 py-0.5 ${
                    signals.risk === "high"
                      ? "bg-rose-500/20 text-rose-300"
                      : signals.risk === "med"
                      ? "bg-amber-500/20 text-amber-300"
                      : "bg-emerald-500/20 text-emerald-300"
                  }`}
                >
                  risk={signals.risk}
                </span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                  p_rag={signals.p_retrieval.toFixed(2)}
                </span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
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

        <div className="space-y-4">
          <ConfidenceGauge confidence={response?.receipt.confidence ?? null} />
          {hasEscalation && (
            <div className="flex items-start gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
              <ArrowUpRight className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <div className="font-semibold">Automatic Escalation Triggered</div>
                <div className="mt-0.5 text-amber-300/90">
                  {response?.receipt.escalations[0]?.from_template} →{" "}
                  {response?.receipt.escalations[0]?.to_template}
                </div>
              </div>
            </div>
          )}
          {!presenterMode && liveEvents.length > 0 && (
            <div className="max-h-32 overflow-y-auto rounded-xl border border-[#1f2738] bg-[#0b0e15] p-2.5 font-mono text-[11px] text-slate-400">
              {liveEvents.map((ev, i) => (
                <div key={i}>
                  [{ev.event_type}] {ev.node_id ?? ""}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Answer Panel */}
      {response && (
        <div
          className={`rounded-xl border p-5 ${
            isAbstained
              ? "border-rose-500/40 bg-rose-500/10"
              : "border-[#1f2738] bg-[#10141f]"
          }`}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              {isAbstained && <AlertTriangle className="h-4 w-4 text-rose-400" />}
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                {isAbstained ? "Safe Abstention" : `Answer (${response.model})`}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleFeedback("up")}
                className={`rounded p-1.5 hover:bg-slate-800 ${
                  feedbackSent === "up" ? "text-emerald-400" : "text-slate-400"
                }`}
                title="Good route & answer (updates bandit)"
              >
                <ThumbsUp className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => handleFeedback("down")}
                className={`rounded p-1.5 hover:bg-slate-800 ${
                  feedbackSent === "down" ? "text-rose-400" : "text-slate-400"
                }`}
                title="Poor route / answer (updates bandit)"
              >
                <ThumbsDown className="h-4 w-4" />
              </button>
            </div>
          </div>
          <div
            className={`mt-3 whitespace-pre-wrap leading-relaxed text-slate-100 ${
              presenterMode ? "text-lg" : "text-sm"
            }`}
          >
            {response.answer}
          </div>
        </div>
      )}

      {/* Route Receipt */}
      <ReceiptDrawer receipt={response?.receipt ?? null} />
    </div>
  );
}
