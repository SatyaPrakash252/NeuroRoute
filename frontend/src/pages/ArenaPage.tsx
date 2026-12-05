import { useState } from "react";
import { Play, Swords } from "lucide-react";
import { FOUR_DEMO_QUERIES } from "../data/demoPacks";
import { routeQuery } from "../lib/api";
import type { PolicyDial, RouteResponse } from "../types/generated";

interface ArenaPageProps {
  policy: PolicyDial;
}

export function ArenaPage({ policy }: ArenaPageProps) {
  const [query, setQuery] = useState(FOUR_DEMO_QUERIES[0].query);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [neuroRes, setNeuroRes] = useState<RouteResponse | null>(null);
  const [fixedRes, setFixedRes] = useState<RouteResponse | null>(null);

  const runRace = async () => {
    if (!query.trim()) return;
    setRunning(true);
    setError(null);
    setNeuroRes(null);
    setFixedRes(null);

    try {
      const [nr, fx] = await Promise.all([
        routeQuery({ query, policy }),
        routeQuery({
          query,
          policy: { quality_bias: 1.0 },
          max_shadow_cost: 0.5,
          max_escalations: 0,
          force_template: "T3_large_verify",
        }),
      ]);
      setNeuroRes(nr);
      setFixedRes(fx);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Arena race failed");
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

  const costDiffPct =
    fxCost > 0 ? (((fxCost - nrCost) / fxCost) * 100).toFixed(1) : "0.0";
  const latDiffPct =
    fxLat > 0 ? (((fxLat - nrLat) / fxLat) * 100).toFixed(1) : "0.0";

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
          <Swords className="h-4 w-4" />
          Side-by-Side Arena: NeuroRoute vs Fixed High-Compute Pipeline
        </div>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="flex-1 rounded-lg border border-slate-800 bg-[#090b10] px-3 py-2 text-sm text-slate-100 focus:border-sky-400 focus:outline-none"
            placeholder="Enter a query to race..."
          />
          <button
            type="button"
            disabled={running}
            onClick={runRace}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {running ? "Racing..." : "Run Race"}
          </button>
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {FOUR_DEMO_QUERIES.map((dq) => (
            <button
              key={dq.id}
              type="button"
              onClick={() => setQuery(dq.query)}
              className="rounded bg-slate-800/80 px-2 py-1 text-xs text-slate-300 hover:bg-slate-700"
            >
              {dq.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error}
        </div>
      )}

      {!neuroRes && !fixedRes && !running && !error && (
        <div className="rounded-xl border border-dashed border-slate-800 bg-[#0d111a] p-8 text-center text-sm text-slate-400">
          Pick a demo query or enter your own above and click <strong>Run Race</strong> to compare
          NeuroRoute against the Fixed B3 Pipeline (<code className="text-sky-300">T3_large_verify</code>).
        </div>
      )}

      {(neuroRes || fixedRes) && (
        <>
          {/* Race Bars */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold uppercase text-slate-400">
                  Shadow Cost Race (indicative)
                </span>
                <span className="font-mono text-emerald-400">{costDiffPct}% delta</span>
              </div>
              <div className="mt-3 space-y-3 font-mono text-xs">
                <div>
                  <div className="flex justify-between text-sky-300">
                    <span>NeuroRoute</span>
                    <span>${nrCost.toFixed(6)}</span>
                  </div>
                  <div className="mt-1 h-3 rounded bg-slate-800">
                    <div
                      className="h-3 rounded bg-sky-400 transition-all duration-500"
                      style={{ width: `${Math.min(100, (nrCost / maxCost) * 100)}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-slate-300">
                    <span>Fixed Max Pipeline</span>
                    <span>${fxCost.toFixed(6)}</span>
                  </div>
                  <div className="mt-1 h-3 rounded bg-slate-800">
                    <div
                      className="h-3 rounded bg-rose-400 transition-all duration-500"
                      style={{ width: `${Math.min(100, (fxCost / maxCost) * 100)}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold uppercase text-slate-400">Latency Race</span>
                <span className="font-mono text-amber-400">{latDiffPct}% delta</span>
              </div>
              <div className="mt-3 space-y-3 font-mono text-xs">
                <div>
                  <div className="flex justify-between text-sky-300">
                    <span>NeuroRoute</span>
                    <span>{nrLat.toFixed(0)} ms</span>
                  </div>
                  <div className="mt-1 h-3 rounded bg-slate-800">
                    <div
                      className="h-3 rounded bg-emerald-400 transition-all duration-500"
                      style={{ width: `${Math.min(100, (nrLat / maxLat) * 100)}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="flex justify-between text-slate-300">
                    <span>Fixed Max Pipeline</span>
                    <span>{fxLat.toFixed(0)} ms</span>
                  </div>
                  <div className="mt-1 h-3 rounded bg-slate-800">
                    <div
                      className="h-3 rounded bg-amber-500 transition-all duration-500"
                      style={{ width: `${Math.min(100, (fxLat / maxLat) * 100)}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Side-by-Side Answers */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-sky-500/40 bg-[#10141f] p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase text-sky-400">
                  NeuroRoute ({neuroRes?.receipt.plans[0]?.template_id})
                </span>
                <span className="font-mono text-xs text-slate-400">
                  conf {((neuroRes?.receipt.confidence?.final ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm text-slate-200">{neuroRes?.answer}</p>
            </div>

            <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase text-slate-400">
                  Fixed Pipeline ({fixedRes?.receipt.plans[0]?.template_id})
                </span>
                <span className="font-mono text-xs text-slate-400">
                  conf {((fixedRes?.receipt.confidence?.final ?? 0) * 100).toFixed(0)}%
                </span>
              </div>
              <p className="mt-3 whitespace-pre-wrap text-sm text-slate-200">{fixedRes?.answer}</p>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
