import { useEffect, useState } from "react";
import { Activity, Sliders } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { FOUR_DEMO_QUERIES } from "../data/demoPacks";
import { fetchRouterState, routeQuery, updatePolicy } from "../lib/api";
import type { BanditState, PolicyDial } from "../types/generated";

interface SelfOptimizePageProps {
  policy: PolicyDial;
  onPolicyChange: (p: PolicyDial) => void;
  wakeEpoch?: number;
}

interface DriftPoint {
  step: number;
  phase: string;
  cost: number;
  confidence: number;
}

export function SelfOptimizePage({ policy, onPolicyChange, wakeEpoch = 0 }: SelfOptimizePageProps) {
  const [bandit, setBandit] = useState<BanditState | null>(null);
  const [loadingState, setLoadingState] = useState(true);
  const [driftRunning, setDriftRunning] = useState(false);
  const [driftCurve, setDriftCurve] = useState<DriftPoint[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadState = async () => {
    setError(null);
    try {
      const st = await fetchRouterState();
      setBandit(st.bandit);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch router state");
    } finally {
      setLoadingState(false);
    }
  };

  useEffect(() => {
    loadState();
  }, [wakeEpoch]);

  const handleDialChange = async (val: number) => {
    const next = { quality_bias: val };
    onPolicyChange(next);
    try {
      await updatePolicy(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to persist policy dial");
    }
  };

  const runLiveDriftStream = async () => {
    setDriftRunning(true);
    setError(null);
    setDriftCurve([]);

    const stream = [
      { phase: "Easy", q: FOUR_DEMO_QUERIES[0].query },
      { phase: "Easy", q: "What is the chemical symbol for water?" },
      { phase: "Drift->HighRisk", q: FOUR_DEMO_QUERIES[3].query },
      { phase: "Drift->RAG", q: FOUR_DEMO_QUERIES[2].query },
      { phase: "Mixed->Tool", q: FOUR_DEMO_QUERIES[1].query },
      { phase: "Mixed->Easy", q: "What does JSON stand for?" },
    ];

    try {
      for (let i = 0; i < stream.length; i++) {
        const res = await routeQuery({ query: stream[i].q, policy });
        setDriftCurve((prev) => [
          ...prev,
          {
            step: i + 1,
            phase: stream[i].phase,
            cost: Number((res.receipt.totals.shadow_cost * 1000).toFixed(4)),
            confidence: Number(((res.receipt.confidence?.final ?? 0) * 100).toFixed(1)),
          },
        ]);
        await loadState();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Drift stream failed");
    } finally {
      setDriftRunning(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            <Sliders className="h-4 w-4 text-amber-400" aria-hidden="true" />
            Live Policy / Budget Dial
          </div>
          <span className="font-mono text-xs tabular-nums text-amber-300">
            quality_bias = {policy.quality_bias.toFixed(2)}
          </span>
        </div>
        <input
          type="range"
          aria-label="Policy quality bias slider"
          min={0}
          max={1}
          step={0.05}
          value={policy.quality_bias}
          onChange={(e) => handleDialChange(parseFloat(e.target.value))}
          className="mt-3 w-full accent-amber-500"
        />
        <div className="mt-1 flex justify-between font-mono text-[11px] text-[var(--text-muted)]">
          <span>0.0 · Minimize Cost &amp; Latency</span>
          <span>0.5 · Balanced Pareto</span>
          <span>1.0 · Max Verification</span>
        </div>
      </div>

      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
              <Activity className="h-4 w-4 text-amber-400" aria-hidden="true" />
              Traffic Drift &amp; LinUCB Bandit Adaptation
            </div>
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
              Executes a 6-step query sequence (Easy -&gt; High-Risk Drift -&gt; Mixed) and logs online bandit updates.
            </p>
          </div>
          <button
            type="button"
            disabled={driftRunning}
            onClick={runLiveDriftStream}
            className="rounded bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-[#111214] hover:bg-amber-400 disabled:opacity-45"
          >
            {driftRunning ? "Streaming..." : "Run Live Drift Stream"}
          </button>
        </div>

        {error && (
          <div role="alert" className="mt-3 rounded border border-orange-500/50 bg-orange-500/10 p-3 text-xs text-orange-200">
            {error}
          </div>
        )}

        {driftCurve.length === 0 ? (
          <div className="mt-3 flex h-44 items-center justify-center rounded border border-dashed border-[var(--border-hairline)] bg-[var(--bg-inset)] px-4 text-center text-xs text-[var(--text-muted)]">
            <p>
              Click <strong className="text-[var(--text-primary)]">Run Live Drift Stream</strong> to observe shadow cost and calibrated confidence across a 6-step shift.
            </p>
          </div>
        ) : (
          <div className="mt-3 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={driftCurve}>
                <CartesianGrid stroke="#272a30" strokeDasharray="3 3" />
                <XAxis dataKey="phase" stroke="#8a877f" fontSize={11} />
                <YAxis yAxisId="left" stroke="#14b8a6" fontSize={11} />
                <YAxis yAxisId="right" orientation="right" stroke="#f59e0b" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0c0d0f",
                    borderColor: "#373b44",
                    color: "#f0ede6",
                    fontSize: 12,
                  }}
                />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="cost"
                  name="Shadow Cost ($ per 1k eq)"
                  stroke="#14b8a6"
                  strokeWidth={2}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="confidence"
                  name="Confidence %"
                  stroke="#f59e0b"
                  strokeWidth={2}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {loadingState && !bandit ? (
        <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4 text-xs text-[var(--text-secondary)]">
          Loading LinUCB bandit state...
        </div>
      ) : bandit ? (
        <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 font-mono text-xs tabular-nums">
            <span className="font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
              LinUCB Bandit State ({bandit.algorithm}, alpha={bandit.alpha})
            </span>
            <span className="text-amber-300">Total rounds: {bandit.total_rounds}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs tabular-nums">
              <thead className="border-b border-[var(--border-hairline)] text-[var(--text-secondary)]">
                <tr>
                  <th className="py-2 pr-4 font-medium">Arm (Template)</th>
                  <th className="py-2 pr-4 font-medium">Pulls</th>
                  <th className="py-2 pr-4 font-medium">Total Reward</th>
                  <th className="py-2 font-medium">Avg Reward</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {Object.values(bandit.arms).map((arm) => (
                  <tr key={arm.arm_id}>
                    <td className="py-2 pr-4 text-amber-300">{arm.arm_id}</td>
                    <td className="py-2 pr-4">{arm.pulls}</td>
                    <td className="py-2 pr-4 text-teal-300">{arm.total_reward.toFixed(3)}</td>
                    <td className="py-2 text-amber-300">{arm.avg_reward.toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </div>
  );
}
