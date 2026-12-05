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
}

interface DriftPoint {
  step: number;
  phase: string;
  cost: number;
  confidence: number;
}

export function SelfOptimizePage({ policy, onPolicyChange }: SelfOptimizePageProps) {
  const [bandit, setBandit] = useState<BanditState | null>(null);
  const [loadingState, setLoadingState] = useState(true);
  const [driftRunning, setDriftRunning] = useState(false);
  const [driftCurve, setDriftCurve] = useState<DriftPoint[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadState = async () => {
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
  }, []);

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

    // Traffic drift sequence: easy -> hard/medical -> math/easy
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
    <div className="space-y-6">
      {/* Budget Dial */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
            <Sliders className="h-4 w-4" />
            Live Policy / Budget Dial
          </div>
          <span className="font-mono text-sm text-slate-200">
            quality_bias = {policy.quality_bias.toFixed(2)}
          </span>
        </div>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={policy.quality_bias}
          onChange={(e) => handleDialChange(parseFloat(e.target.value))}
          className="mt-4 w-full accent-sky-400"
        />
        <div className="mt-1 flex justify-between text-xs text-slate-400">
          <span>0.0 — Minimize Cost &amp; Latency</span>
          <span>0.5 — Balanced Pareto</span>
          <span>1.0 — Maximize Verification &amp; Quality</span>
        </div>
      </div>

      {/* Traffic Drift Runner */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
              <Activity className="h-4 w-4" />
              Live Traffic Drift &amp; LinUCB Bandit Adaptation
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Executes a 6-step real query stream (Easy → High-Risk Drift → Mixed) and logs real bandit updates.
            </p>
          </div>
          <button
            type="button"
            disabled={driftRunning}
            onClick={runLiveDriftStream}
            className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {driftRunning ? "Streaming..." : "Run Live Drift Stream"}
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded bg-rose-500/10 p-3 text-xs text-rose-300">{error}</div>
        )}

        {driftCurve.length === 0 ? (
          <div className="mt-4 flex h-44 items-center justify-center rounded-lg border border-dashed border-slate-800 bg-[#0b0e15] px-4 text-center text-xs text-slate-500">
            Click <strong>Run Live Drift Stream</strong> to watch real shadow cost and calibrated confidence adapt across a 6-step workload shift.
          </div>
        ) : (
          <div className="mt-4 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={driftCurve}>
                <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                <XAxis dataKey="phase" stroke="#94a3b8" fontSize={11} />
                <YAxis yAxisId="left" stroke="#10b981" fontSize={11} />
                <YAxis yAxisId="right" orientation="right" stroke="#38bdf8" fontSize={11} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0b0e15", borderColor: "#1f2738", fontSize: 12 }}
                />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey="cost"
                  name="Cost ($ per 1k eq)"
                  stroke="#10b981"
                  strokeWidth={2}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="confidence"
                  name="Confidence %"
                  stroke="#38bdf8"
                  strokeWidth={2}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Bandit Arm Table */}
      {loadingState && !bandit ? (
        <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4 text-xs text-slate-400">
          Loading LinUCB bandit state...
        </div>
      ) : bandit ? (
        <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
          <div className="mb-3 flex items-center justify-between text-xs">
            <span className="font-semibold uppercase text-slate-400">
              LinUCB Bandit State ({bandit.algorithm}, alpha={bandit.alpha})
            </span>
            <span className="font-mono text-sky-300">Total rounds: {bandit.total_rounds}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Arm (Template)</th>
                  <th className="py-2 pr-4">Pulls</th>
                  <th className="py-2 pr-4">Total Reward</th>
                  <th className="py-2">Avg Reward</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {Object.values(bandit.arms).map((arm) => (
                  <tr key={arm.arm_id}>
                    <td className="py-2 pr-4 text-sky-300">{arm.arm_id}</td>
                    <td className="py-2 pr-4">{arm.pulls}</td>
                    <td className="py-2 pr-4 text-emerald-400">{arm.total_reward.toFixed(3)}</td>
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
