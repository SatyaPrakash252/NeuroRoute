import { useCallback, useEffect, useState } from "react";
import { FlaskConical, Play, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import {
  fetchBenchRunAnalysis,
  fetchBenchRunDetail,
  fetchBenchRuns,
  triggerLiveBench,
  type BenchRunAnalysis,
} from "../lib/api";
import type { BenchmarkRunSummary } from "../types/generated";

export function BenchmarkLabPage() {
  const [runs, setRuns] = useState<BenchmarkRunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [runningLive, setRunningLive] = useState(false);
  const [selectedSystem, setSelectedSystem] = useState("B1");
  const [showAblations, setShowAblations] = useState(true);
  const [analysis, setAnalysis] = useState<BenchRunAnalysis | null>(null);
  const [selectedAnalysisFile, setSelectedAnalysisFile] = useState<string>("");
  const [detailModal, setDetailModal] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAnalysis = async (filename: string) => {
    setSelectedAnalysisFile(filename);
    try {
      const a = await fetchBenchRunAnalysis(filename);
      setAnalysis(a);
    } catch (err) {
      setAnalysis(null);
      setError(err instanceof Error ? err.message : "Failed to analyze benchmark run");
    }
  };

  const loadRuns = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchBenchRuns();
      setRuns(data);
      const preferred =
        data.find((r) => r.system_id === "B6") ??
        data.find((r) => r.system_id === "B5") ??
        data[0];
      if (preferred) {
        await loadAnalysis(preferred.file);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load benchmark runs");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  const handleRunSample = async () => {
    setRunningLive(true);
    setError(null);
    try {
      await triggerLiveBench(selectedSystem, 5);
      await loadRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Live benchmark failed");
    } finally {
      setRunningLive(false);
    }
  };

  const inspectFile = async (filename: string) => {
    try {
      const data = await fetchBenchRunDetail(filename);
      setDetailModal(JSON.stringify(data, null, 2).slice(0, 4000));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to read file");
    }
  };

  const visibleRuns = runs.filter(
    (r) => showAblations || !r.system_id.startsWith("ablation_")
  );

  const SYSTEM_COLORS: Record<string, string> = {
    B6: "#10b981",
    B5: "#38bdf8",
    B3: "#fb7185",
    B1: "#fbbf24",
    B2: "#a78bfa",
    B4: "#94a3b8",
  };

  const chartData = visibleRuns.map((r) => ({
    name: `${r.system_id} (${r.split})`,
    system: r.system_id,
    accuracyPct: Number(((r.summary.accuracy ?? 0) * 100).toFixed(1)),
    costPer1k: Number((r.summary.shadow_cost_per_1k ?? 0).toFixed(4)),
    p50Ms: Number((r.summary.p50_latency_ms ?? 0).toFixed(0)),
    fill: SYSTEM_COLORS[r.system_id] ?? "#64748b",
  }));

  const b6Test = visibleRuns.find((r) => r.system_id === "B6" && r.split === "test");
  const b3Test = visibleRuns.find((r) => r.system_id === "B3" && r.split === "test");
  const headlineAvailable =
    b6Test &&
    b3Test &&
    (b6Test.summary.count ?? 0) > 0 &&
    b6Test.summary.count === b3Test.summary.count;
  const costReductionPct =
    headlineAvailable && (b3Test.summary.shadow_cost_per_1k ?? 0) > 0
      ? (((b3Test.summary.shadow_cost_per_1k - b6Test.summary.shadow_cost_per_1k) /
          b3Test.summary.shadow_cost_per_1k) *
          100).toFixed(1)
      : null;
  const latReductionPct =
    headlineAvailable && (b3Test.summary.p50_latency_ms ?? 0) > 0
      ? (((b3Test.summary.p50_latency_ms - b6Test.summary.p50_latency_ms) /
          b3Test.summary.p50_latency_ms) *
          100).toFixed(1)
      : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
            <FlaskConical className="h-4 w-4" />
            Benchmark Lab (Stored Runs in /bench/results)
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Every metric displayed here comes strictly from stored JSON run files with git commit & timestamp.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={showAblations}
              onChange={(e) => setShowAblations(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900"
            />
            Show Ablations
          </label>

          <select
            value={selectedSystem}
            onChange={(e) => setSelectedSystem(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#090b10] px-2.5 py-1.5 text-xs text-slate-200"
          >
            <option value="B1">B1 Always-Small</option>
            <option value="B3">B3 Fixed Pipeline</option>
            <option value="B5">B5 NeuroRoute</option>
            <option value="B6">B6 NeuroRoute + Bandit</option>
          </select>

          <button
            type="button"
            disabled={runningLive}
            onClick={handleRunSample}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {runningLive ? "Running 5 queries..." : "Run Small Live Sample"}
          </button>

          <button
            type="button"
            onClick={loadRuns}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 hover:bg-slate-800"
            title="Refresh stored runs"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error}
        </div>
      )}

      {visibleRuns.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 bg-[#0d111a] p-8 text-center text-sm text-slate-400">
          No stored benchmark runs found in <code className="text-sky-300">/bench/results/</code> yet.
          Add free provider keys to <code className="text-sky-300">.env</code> and click{" "}
          <strong>Run Small Live Sample</strong> or run <code className="text-sky-300">make bench</code>.
        </div>
      ) : (
        <>
          {headlineAvailable && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
              <span className="font-semibold text-emerald-300">
                Headline (N={b6Test.summary.count} matched test queries, commit{" "}
                {b6Test.git_commit ?? "-"}):
              </span>{" "}
              B6 achieves {((b6Test.summary.accuracy ?? 0) * 100).toFixed(2)}% accuracy vs B3{" "}
              {((b3Test.summary.accuracy ?? 0) * 100).toFixed(2)}%
              {costReductionPct ? ` at ${costReductionPct}% lower shadow cost at public list prices` : ""}
              {latReductionPct ? ` and ${latReductionPct}% lower median latency` : ""}.{" "}
              <span className="text-slate-300">
                (Bootstrap 95% CIs overlap at N={b6Test.summary.count}; dollar amounts reflect shadow list prices, not free-tier spend.)
              </span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Pareto Frontier */}
            <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold uppercase text-slate-400">
                  Pareto Frontier: Shadow Cost $/1k (list prices) vs Accuracy %
                </span>
                <span className="text-[11px] text-emerald-400">
                  Top-left = Better (Higher Acc, Lower Cost)
                </span>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 18, right: 28, bottom: 10, left: 0 }}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                    <XAxis
                      type="number"
                      dataKey="costPer1k"
                      name="Shadow $/1k (list prices)"
                      stroke="#94a3b8"
                      fontSize={11}
                    />
                    <YAxis
                      type="number"
                      dataKey="accuracyPct"
                      name="Accuracy %"
                      domain={[(dataMin: number) => Math.max(0, Math.floor((dataMin - 10) / 10) * 10), 100]}
                      stroke="#94a3b8"
                      fontSize={11}
                    />
                    <ZAxis dataKey="name" name="System" />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0b0e15", borderColor: "#1f2738", fontSize: 12 }}
                    />
                    <Scatter data={chartData}>
                      {chartData.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                      <LabelList dataKey="system" position="top" fill="#e2e8f0" fontSize={10} />
                    </Scatter>
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Median Latency */}
            <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
              <div className="mb-3 text-xs font-semibold uppercase text-slate-400">
                Median p50 Latency (ms) by Run
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                    <XAxis dataKey="system" stroke="#94a3b8" fontSize={11} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0b0e15", borderColor: "#1f2738", fontSize: 12 }}
                    />
                    <Bar dataKey="p50Ms" name="p50 Latency (ms)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Results Table */}
          <div className="overflow-x-auto rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
            <table className="w-full text-left font-mono text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-4">System</th>
                  <th className="py-2 pr-4">Split</th>
                  <th className="py-2 pr-4">Commit</th>
                  <th className="py-2 pr-4">N</th>
                  <th className="py-2 pr-4">Accuracy</th>
                  <th className="py-2 pr-4">Shadow $/1k (list prices)</th>
                  <th className="py-2 pr-4">p50 ms</th>
                  <th className="py-2 pr-4">ECE</th>
                  <th className="py-2">Raw File</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {visibleRuns.map((r) => (
                  <tr key={r.file}>
                    <td className="py-2 pr-4 font-semibold text-sky-300">{r.system_id}</td>
                    <td className="py-2 pr-4 text-slate-300">{r.split}</td>
                    <td className="py-2 pr-4 text-slate-400">{r.git_commit ?? "-"}</td>
                    <td className="py-2 pr-4">{r.summary.count ?? 0}</td>
                    <td className="py-2 pr-4 text-emerald-400">
                      {((r.summary.accuracy ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2 pr-4 text-emerald-300">
                      ${(r.summary.shadow_cost_per_1k ?? 0).toFixed(4)}
                    </td>
                    <td className="py-2 pr-4 text-amber-300">
                      {(r.summary.p50_latency_ms ?? 0).toFixed(0)}
                    </td>
                    <td className="py-2 pr-4 text-slate-300">
                      {r.summary.ece !== undefined && r.summary.ece !== null
                        ? r.summary.ece.toFixed(3)
                        : "-"}
                    </td>
                    <td className="py-2 flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => loadAnalysis(r.file)}
                        className={`rounded px-1.5 py-0.5 text-[11px] ${
                          selectedAnalysisFile === r.file
                            ? "bg-sky-500/20 text-sky-300"
                            : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                        }`}
                      >
                        Analyze
                      </button>
                      <button
                        type="button"
                        onClick={() => inspectFile(r.file)}
                        className="text-sky-400 underline hover:text-sky-300"
                      >
                        {r.file}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Per-Category Breakdown & Calibration Reliability Diagram */}
          {analysis && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
                <div className="mb-3 flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase text-slate-400">
                    Per-Category Accuracy ({analysis.system_id})
                  </span>
                  <span className="font-mono text-slate-400">{analysis.file}</span>
                </div>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analysis.categories}>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                      <XAxis dataKey="category" stroke="#94a3b8" fontSize={11} />
                      <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                      <Tooltip
                        contentStyle={{ backgroundColor: "#0b0e15", borderColor: "#1f2738", fontSize: 12 }}
                      />
                      <Bar dataKey="accuracy_pct" name="Accuracy %" fill="#10b981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
                <div className="mb-3 flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase text-slate-400">
                    Calibration Reliability Diagram
                  </span>
                  <span className="font-mono text-sky-300">
                    {analysis.ece !== null ? `ECE = ${analysis.ece.toFixed(4)}` : "No confidence field"}
                  </span>
                </div>
                {analysis.reliability_bins.length === 0 ? (
                  <div className="flex h-56 items-center justify-center text-xs text-slate-500">
                    Select a run with confidence scores (B3–B6 or ablations) to inspect calibration.
                  </div>
                ) : (
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={analysis.reliability_bins
                          .filter((b) => b.count > 0)
                          .map((b) => ({
                            bin: b.bin,
                            confidence: Number(((b.avg_confidence ?? 0) * 100).toFixed(1)),
                            accuracy: Number(((b.accuracy ?? 0) * 100).toFixed(1)),
                            ideal: Number((b.bin_mid * 100).toFixed(1)),
                          }))}
                      >
                        <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                        <XAxis dataKey="bin" stroke="#94a3b8" fontSize={11} />
                        <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                        <Tooltip
                          contentStyle={{ backgroundColor: "#0b0e15", borderColor: "#1f2738", fontSize: 12 }}
                        />
                        <Line type="monotone" dataKey="ideal" name="Ideal y=x" stroke="#475569" strokeDasharray="4 4" dot={false} />
                        <Line type="monotone" dataKey="confidence" name="Predicted Conf %" stroke="#38bdf8" strokeWidth={2} />
                        <Line type="monotone" dataKey="accuracy" name="Observed Acc %" stroke="#10b981" strokeWidth={2} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {detailModal && (
        <div className="rounded-xl border border-slate-700 bg-[#0b0e15] p-4">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
            <span>Raw Benchmark Run JSON Preview</span>
            <button
              type="button"
              onClick={() => setDetailModal(null)}
              className="text-sky-400 hover:underline"
            >
              Close
            </button>
          </div>
          <pre className="max-h-72 overflow-auto font-mono text-[11px] text-slate-300">
            {detailModal}
          </pre>
        </div>
      )}
    </div>
  );
}
