import { useState } from "react";
import { Play, Swords } from "lucide-react";
import { FOUR_DEMO_QUERIES } from "../data/demoPacks";
import { routeQuery, type EngineStatus } from "../lib/api";
import type { PolicyDial, RouteResponse } from "../types/generated";

interface ArenaPageProps {
  policy: PolicyDial;
  engineStatus?: EngineStatus;
}

export function ArenaPage({ policy, engineStatus }: ArenaPageProps) {
  const [query, setQuery] = useState(FOUR_DEMO_QUERIES[2].query);
  const [running, setRunning] = useState(false);
  const [replayMode, setReplayMode] = useState(false);
  const [fallbackNote, setFallbackNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [neuroRes, setNeuroRes] = useState<RouteResponse | null>(null);
  const [fixedRes, setFixedRes] = useState<RouteResponse | null>(null);

  const runPair = async (useReplay: boolean) => {
    return Promise.all([
      routeQuery({ query, policy, replay: useReplay }),
      routeQuery({
        query,
        policy: { quality_bias: 1.0 },
        max_shadow_cost: 0.5,
        max_escalations: 0,
        force_template: "T3_large_verify",
        replay: useReplay,
      }),
    ]);
  };

  const runRace = async () => {
    if (!query.trim()) return;
    setRunning(true);
    setError(null);
    setFallbackNote(null);
    setNeuroRes(null);
    setFixedRes(null);

    try {
      const [nr, fx] = await runPair(replayMode);
      const needsReplay =
        !replayMode &&
        ((nr.receipt.flags.includes("provider_unavailable") && !nr.receipt.flags.includes("replayed")) ||
          (fx.receipt.flags.includes("provider_unavailable") && !fx.receipt.flags.includes("replayed")));
      if (needsReplay) {
        const [rNr, rFx] = await runPair(true);
        setFallbackNote("Live providers unavailable or rate-limited — displaying Replay: stored real runs.");
        setNeuroRes(rNr);
        setFixedRes(rFx);
      } else {
        setNeuroRes(nr);
        setFixedRes(fx);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Arena race failed";
      const isAuthOrValidation = /\(400\)|\(401\)|\(409\)|\(413\)/.test(msg);
      if (!replayMode && !isAuthOrValidation) {
        try {
          const [rNr, rFx] = await runPair(true);
          setFallbackNote("Live providers unavailable or rate-limited — displaying Replay: stored real runs.");
          setNeuroRes(rNr);
          setFixedRes(rFx);
          return;
        } catch {
          // Surface original error if Replay is also unreachable
        }
      }
      setError(msg);
    } finally {
      setRunning(false);
    }
  };

  const nrCost = neuroRes?.receipt.totals.shadow_cost ?? 0;
  const fxCost = fixedRes?.receipt.totals.shadow_cost ?? 0;
  const maxCost = Math.max(nrCost, fxCost, 1e-6);

  const nrLat = neuroRes?.receipt.totals.latency_ms ?? 0;
  const fxLat = fixedRes?.receipt.totals.latency_ms ?? 0;
  const maxLat = Math.max(nrLat, fxLat, 1);

  const costDiff = fxCost > 0 ? ((fxCost - nrCost) / fxCost) * 100 : 0;
  const latDiff = fxLat > 0 ? ((fxLat - nrLat) / fxLat) * 100 : 0;
  const costDeltaLabel =
    costDiff >= 0 ? `${costDiff.toFixed(1)}% cheaper` : `+${Math.abs(costDiff).toFixed(1)}% cost`;
  const latDeltaLabel =
    latDiff >= 0 ? `${latDiff.toFixed(1)}% faster` : `+${Math.abs(latDiff).toFixed(1)}% slower`;

  return (
    <div className="space-y-4">
      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            <Swords className="h-4 w-4 text-amber-400" aria-hidden="true" />
            Side-by-Side Arena · NeuroRoute vs Fixed High-Compute Pipeline (B3)
          </div>
          <button
            type="button"
            aria-pressed={replayMode}
            onClick={() => setReplayMode((v) => !v)}
            className={`rounded border px-2.5 py-1 font-mono text-[11px] transition-colors ${
              replayMode
                ? "border-amber-500/70 bg-amber-500/15 text-amber-300"
                : "border-[var(--border-hairline)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
            }`}
            title="Compare stored NeuroRoute vs B3 runs from /bench/results"
          >
            {replayMode ? "REPLAY: ON" : "Replay Stored"}
          </button>
        </div>
        <div className="mt-3 flex flex-col gap-2.5 sm:flex-row">
          <input
            type="text"
            aria-label="Arena prompt input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-3 py-2 text-sm text-[var(--text-primary)] focus:border-amber-400 focus:outline-none"
            placeholder="Enter a prompt to compare pipelines..."
          />
          <button
            type="button"
            disabled={running}
            onClick={runRace}
            className="inline-flex items-center justify-center gap-2 rounded bg-amber-500 px-4 py-2 text-xs font-semibold text-[#111214] hover:bg-amber-400 disabled:opacity-45"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {running ? "Racing..." : "Run Race"}
          </button>
        </div>
        {running && engineStatus === "waking" && (
          <div className="mt-2 font-mono text-[11px] text-amber-300">
            Cloud free-tier engine is waking up (~30–50s on first request)...
          </div>
        )}
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {FOUR_DEMO_QUERIES.map((dq) => (
            <button
              key={dq.id}
              type="button"
              onClick={() => setQuery(dq.query)}
              className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-2 py-1 font-mono text-[11px] text-[var(--text-secondary)] hover:border-amber-500/50 hover:text-[var(--text-primary)]"
            >
              {dq.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded border border-orange-500/50 bg-orange-500/10 p-3 text-xs text-orange-200">
          {error}
        </div>
      )}

      {!neuroRes && !fixedRes && !running && !error && (
        <div className="rounded border border-dashed border-[var(--border-hairline)] bg-[var(--bg-inset)] p-8 text-center text-xs text-[var(--text-secondary)]">
          <p>
            Pick a stored prompt or enter your own and click <strong>Run Race</strong> to compare
            NeuroRoute against Fixed B3 (<code className="text-amber-300">T3_large_verify</code>).
          </p>
          <p className="mt-2 font-mono text-[11px] text-[var(--text-muted)]">
            Single-query race. Benchmark Lab has the N=30 evidence.
          </p>
        </div>
      )}

      {(neuroRes || fixedRes) && (
        <>
          {(fallbackNote ||
            neuroRes?.receipt.flags.includes("replayed") ||
            fixedRes?.receipt.flags.includes("replayed")) && (
            <div
              role="status"
              className="rounded border border-amber-500/60 bg-amber-500/15 px-3 py-2 text-xs text-amber-200"
            >
              {fallbackNote ?? (
                <>
                  Displaying{" "}
                  <span className="font-mono font-semibold uppercase">Replay: stored real runs</span>.
                </>
              )}
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
              <div className="flex items-center justify-between font-mono text-xs tabular-nums">
                <span className="font-semibold uppercase text-[var(--text-secondary)]">
                  Shadow Cost Race (list prices)
                </span>
                <span className="text-teal-300">{costDeltaLabel}</span>
              </div>
              <div className="mt-3 space-y-3 font-mono text-xs tabular-nums">
                <div>
                  <div className="flex justify-between text-amber-300">
                    <span>NeuroRoute</span>
                    <span>${nrCost.toFixed(6)}</span>
                  </div>
                  <div className="mt-1 h-2.5 rounded-sm bg-[var(--bg-inset)]">
                    <div
                      className="h-2.5 rounded-sm bg-amber-500 transition-all duration-300"
                      style={{ width: `${Math.min(100, (nrCost / maxCost) * 100)}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-[var(--text-secondary)]">
                    <span>Fixed B3 Pipeline</span>
                    <span>${fxCost.toFixed(6)}</span>
                  </div>
                  <div className="mt-1 h-2.5 rounded-sm bg-[var(--bg-inset)]">
                    <div
                      className="h-2.5 rounded-sm bg-orange-500 transition-all duration-300"
                      style={{ width: `${Math.min(100, (fxCost / maxCost) * 100)}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
              <div className="flex items-center justify-between font-mono text-xs tabular-nums">
                <span className="font-semibold uppercase text-[var(--text-secondary)]">
                  Latency Race
                </span>
                <span className="text-amber-300">{latDeltaLabel}</span>
              </div>
              <div className="mt-3 space-y-3 font-mono text-xs tabular-nums">
                <div>
                  <div className="flex justify-between text-teal-300">
                    <span>NeuroRoute</span>
                    <span>{nrLat.toFixed(0)} ms</span>
                  </div>
                  <div className="mt-1 h-2.5 rounded-sm bg-[var(--bg-inset)]">
                    <div
                      className="h-2.5 rounded-sm bg-teal-500 transition-all duration-300"
                      style={{ width: `${Math.min(100, (nrLat / maxLat) * 100)}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-[var(--text-secondary)]">
                    <span>Fixed B3 Pipeline</span>
                    <span>{fxLat.toFixed(0)} ms</span>
                  </div>
                  <div className="mt-1 h-2.5 rounded-sm bg-[var(--bg-inset)]">
                    <div
                      className="h-2.5 rounded-sm bg-orange-500 transition-all duration-300"
                      style={{ width: `${Math.min(100, (fxLat / maxLat) * 100)}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded border border-amber-500/45 bg-[var(--bg-panel)] p-4">
              <div className="flex items-center justify-between font-mono text-xs tabular-nums">
                <span className="font-semibold uppercase text-amber-300">
                  NeuroRoute ({neuroRes?.receipt.plans[0]?.template_id})
                </span>
                <span className="text-[var(--text-muted)]">
                  conf {((neuroRes?.receipt.confidence?.final ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm text-[var(--text-primary)]">
                {neuroRes?.answer}
              </p>
            </div>

            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
              <div className="flex items-center justify-between font-mono text-xs tabular-nums">
                <span className="font-semibold uppercase text-[var(--text-secondary)]">
                  Fixed Pipeline ({fixedRes?.receipt.plans[0]?.template_id})
                </span>
                <span className="text-[var(--text-muted)]">
                  conf {((fixedRes?.receipt.confidence?.final ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm text-[var(--text-primary)]">
                {fixedRes?.answer}
              </p>
            </div>
          </div>

          <p className="font-mono text-xs text-[var(--text-muted)]">
            Single-query race. Benchmark Lab has the N=30 evidence.
          </p>
        </>
      )}
    </div>
  );
}
