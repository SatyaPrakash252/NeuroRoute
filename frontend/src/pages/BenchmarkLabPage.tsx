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
} from "recharts";
import {
  fetchBenchRunAnalysis,
  fetchBenchRunDetail,
  fetchBenchRuns,
  triggerLiveBench,
  type BenchRunAnalysis,
  type EngineStatus,
} from "../lib/api";
import type { BenchmarkRunSummary } from "../types/generated";

const SYSTEM_COLORS: Record<string, string> = {
  B6: "#f59e0b", // Amber: NeuroRoute + Bandit active path
  B5: "#14b8a6", // Teal: NeuroRoute savings
  B3: "#f97316", // Red-Orange: Fixed high-compute baseline
  B1: "#f0ede6", // Off-white: Always-Small
  B2: "#94a3b8", // Steel: Always-Large
  B4: "#6b7280", // Neutral gray: Static Rules
};

function shortRunLabel(systemId: string, split: string): string {
  const base = systemId
    .replace("ablation_no_retrieval_gating", "abl:rag")
    .replace("ablation_no_escalation", "abl:esc")
    .replace("ablation_no_cache", "abl:cache")
    .replace("ablation_", "abl:");
  return split !== "test" ? `${base} (${split})` : base;
}

interface BenchmarkLabPageProps {
  wakeEpoch?: number;
  engineStatus?: EngineStatus;
}

export function BenchmarkLabPage({ wakeEpoch = 0, engineStatus }: BenchmarkLabPageProps) {
  const [runs, setRuns] = useState<BenchmarkRunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [runningLive, setRunningLive] = useState(false);
  const [selectedSystem, setSelectedSystem] = useState("B1");
  const [showAblations, setShowAblations] = useState(false);
  const [showSmokeRuns, setShowSmokeRuns] = useState(false);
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
        data.find((r) => r.system_id === "B6" && r.split === "test") ??
        data.find((r) => r.system_id === "B5" && r.split === "test") ??
        data.find((r) => !isSmokeRun(r)) ??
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
  }, [loadRuns, wakeEpoch]);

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

  const isSmokeRun = (r: BenchmarkRunSummary) =>
    r.split === "val" && (r.summary.count ?? 0) <= 10;

  const visibleRuns = runs.filter(
    (r) => showAblations || !r.system_id.startsWith("ablation_")
  );

  const chartRuns = visibleRuns.filter((r) => showSmokeRuns || !isSmokeRun(r));

  const chartData = chartRuns
    .filter((r) => Number.isFinite(r.summary.accuracy) && Number.isFinite(r.summary.shadow_cost_per_1k))
    .map((r) => ({
      name: isSmokeRun(r) ? `${r.system_id} (N=${r.summary.count ?? 0} smoke test)` : `${r.system_id} (${r.split})`,
      system: shortRunLabel(r.system_id, r.split),
      accuracyPct: Math.min(100, Number(((r.summary.accuracy ?? 0) * 100).toFixed(1))),
      costPer1k: Number((r.summary.shadow_cost_per_1k ?? 0).toFixed(4)),
      p50Ms: Number((r.summary.p50_latency_ms ?? 0).toFixed(0)),
      fill: SYSTEM_COLORS[r.system_id] ?? "#8a877f",
    }));

  const finiteAccs = chartData.map((d) => d.accuracyPct).filter(Number.isFinite);
  const yMin =
    finiteAccs.length > 0
      ? Math.max(0, Math.floor((Math.min(...finiteAccs) - 8) / 10) * 10)
      : 0;

  const b6Test = visibleRuns.find((r) => r.system_id === "B6" && r.split === "test");
  const b3Test = visibleRuns.find((r) => r.system_id === "B3" && r.split === "test");
  const headlineAvailable =
    b6Test &&
    b3Test &&
    (b6Test.summary.count ?? 0) > 0 &&
    b6Test.summary.count === b3Test.summary.count;
  const costReductionPct =
    headlineAvailable && (b3Test.summary.shadow_cost_per_1k ?? 0) > 0
      ? (
          ((b3Test.summary.shadow_cost_per_1k - b6Test.summary.shadow_cost_per_1k) /
            b3Test.summary.shadow_cost_per_1k) *
          100
        ).toFixed(1)
      : null;
  const latReductionPct =
    headlineAvailable && (b3Test.summary.p50_latency_ms ?? 0) > 0
      ? (
          ((b3Test.summary.p50_latency_ms - b6Test.summary.p50_latency_ms) /
            b3Test.summary.p50_latency_ms) *
          100
        ).toFixed(1)
      : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-3.5">
        <div>
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
            <FlaskConical className="h-4 w-4 text-amber-400" aria-hidden="true" />
            Benchmark Lab · Stored Runs (/bench/results)
          </div>
          <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
            All figures come directly from stored JSON run files tagged with git commit and timestamp.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex cursor-pointer items-center gap-1.5 text-xs text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={showAblations}
              onChange={(e) => setShowAblations(e.target.checked)}
              className="rounded border-[var(--border-strong)] bg-[var(--bg-inset)] accent-amber-500"
            />
            Show Ablations (N=20)
          </label>

          <label className="flex cursor-pointer items-center gap-1.5 text-xs text-[var(--text-secondary)]">
            <input
              type="checkbox"
              checked={showSmokeRuns}
              onChange={(e) => setShowSmokeRuns(e.target.checked)}
              className="rounded border-[var(--border-strong)] bg-[var(--bg-inset)] accent-amber-500"
            />
            Plot N&lt;=10 Smoke Runs
          </label>

          <select
            aria-label="Select system for live sample"
            value={selectedSystem}
            onChange={(e) => setSelectedSystem(e.target.value)}
            className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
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
            className="inline-flex items-center gap-1.5 rounded bg-amber-500 px-3 py-1.5 text-xs font-semibold text-[#111214] hover:bg-amber-400 disabled:opacity-45"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {runningLive ? "Running 5 queries..." : "Run Small Live Sample"}
          </button>

          <button
            type="button"
            aria-label="Refresh stored runs"
            onClick={loadRuns}
            className="rounded border border-[var(--border-hairline)] p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
            title="Refresh stored runs"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded border border-orange-500/50 bg-orange-500/10 p-3 text-xs text-orange-200"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={loadRuns}
            className="rounded border border-orange-400/50 px-2.5 py-1 font-mono text-[11px] hover:bg-orange-500/20"
          >
            Retry
          </button>
        </div>
      )}

      {loading && visibleRuns.length === 0 ? (
        <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-8 text-center font-mono text-xs text-[var(--text-secondary)]">
          {engineStatus === "waking"
            ? "Waking cloud benchmark engine (~30–50s on free-tier cold start)..."
            : "Loading stored benchmark runs (/bench/results)..."}
        </div>
      ) : visibleRuns.length === 0 ? (
        !error && (
          <div className="rounded border border-dashed border-[var(--border-hairline)] bg-[var(--bg-inset)] p-8 text-center text-sm text-[var(--text-secondary)]">
            No stored benchmark runs found in <code className="text-amber-300">/bench/results/</code>.
          </div>
        )
      ) : (
        <>
          {headlineAvailable && (
            <div className="rounded border border-teal-500/40 bg-teal-500/10 px-4 py-2.5 text-xs tabular-nums text-[var(--text-primary)]">
              <span className="font-mono font-semibold text-teal-300">
                HEADLINE (N={b6Test.summary.count} matched test queries, commit{" "}
                {b6Test.git_commit ?? "-"}):
              </span>{" "}
              B6 achieves {((b6Test.summary.accuracy ?? 0) * 100).toFixed(2)}% accuracy vs B3{" "}
              {((b3Test.summary.accuracy ?? 0) * 100).toFixed(2)}%
              {costReductionPct ? ` at ${costReductionPct}% lower shadow cost at public list prices` : ""}
              {latReductionPct ? ` and ${latReductionPct}% lower median latency` : ""}.{" "}
              <span className="text-[var(--text-secondary)]">
                (95% bootstrap CIs overlap at N={b6Test.summary.count}; dollar figures are list-price shadow estimates.)
              </span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Pareto Frontier */}
            <div className="min-w-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-mono font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                  Pareto Frontier: Shadow $/1k (list) vs Accuracy %
                </span>
                <span className="font-mono text-[11px] text-teal-300">
                  Top-left = Better (Higher Acc, Lower Cost)
                </span>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 18, right: 32, bottom: 10, left: 0 }}>
                    <CartesianGrid stroke="#272a30" strokeDasharray="3 3" />
                    <XAxis
                      type="number"
                      dataKey="costPer1k"
                      name="Shadow $/1k (list prices)"
                      padding={{ left: 26, right: 36 }}
                      stroke="#8a877f"
                      fontSize={11}
                    />
                    <YAxis
                      type="number"
                      dataKey="accuracyPct"
                      name="Accuracy %"
                      domain={[yMin, 100]}
                      padding={{ top: 10, bottom: 8 }}
                      stroke="#8a877f"
                      fontSize={11}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0c0d0f",
                        borderColor: "#373b44",
                        color: "#f0ede6",
                        fontSize: 12,
                      }}
                    />
                    <Scatter data={chartData} isAnimationActive={false}>
                      {chartData.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                      <LabelList dataKey="system" position="top" offset={8} fill="#f0ede6" fontSize={10} />
                    </Scatter>
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Median Latency */}
            <div className="min-w-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
              <div className="mb-3 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Median p50 Latency (ms) by Stored Run
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 12, bottom: 10, left: 0 }}>
                    <CartesianGrid stroke="#272a30" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="system"
                      interval={0}
                      stroke="#8a877f"
                      fontSize={10}
                    />
                    <YAxis stroke="#8a877f" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0c0d0f",
                        borderColor: "#373b44",
                        color: "#f0ede6",
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="p50Ms" name="p50 Latency (ms)" radius={[2, 2, 0, 0]} isAnimationActive={false}>
                      {chartData.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Results Table */}
          <div className="overflow-x-auto rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
            <table className="w-full text-left font-mono text-xs tabular-nums">
              <thead className="border-b border-[var(--border-hairline)] text-[var(--text-secondary)]">
                <tr>
                  <th className="py-2 pr-4 font-medium">System</th>
                  <th className="py-2 pr-4 font-medium">Split</th>
                  <th className="py-2 pr-4 font-medium">Commit</th>
                  <th className="py-2 pr-4 font-medium">N</th>
                  <th className="py-2 pr-4 font-medium">Accuracy</th>
                  <th className="py-2 pr-4 font-medium">Shadow $/1k (list)</th>
                  <th className="py-2 pr-4 font-medium">p50 ms</th>
                  <th className="py-2 pr-4 font-medium">ECE</th>
                  <th className="py-2 font-medium">Raw File</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {visibleRuns.map((r) => (
                  <tr key={r.file}>
                    <td className="py-2 pr-4 font-semibold text-amber-300">{r.system_id}</td>
                    <td className="py-2 pr-4 text-[var(--text-secondary)]">
                      {r.split}
                      {isSmokeRun(r) ? (
                        <span className="ml-1.5 rounded border border-[var(--border-strong)] px-1 py-0.5 text-[10px] text-[var(--text-muted)]">
                          smoke
                        </span>
                      ) : null}
                    </td>
                    <td className="py-2 pr-4 text-[var(--text-muted)]">{r.git_commit ?? "-"}</td>
                    <td className="py-2 pr-4">{r.summary.count ?? 0}</td>
                    <td className="py-2 pr-4 text-teal-300">
                      {((r.summary.accuracy ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2 pr-4 text-teal-300">
                      ${(r.summary.shadow_cost_per_1k ?? 0).toFixed(4)}
                    </td>
                    <td className="py-2 pr-4 text-amber-300">
                      {(r.summary.p50_latency_ms ?? 0).toFixed(0)}
                    </td>
                    <td className="py-2 pr-4 text-[var(--text-secondary)]">
                      {r.summary.ece !== undefined && r.summary.ece !== null
                        ? r.summary.ece.toFixed(3)
                        : "-"}
                    </td>
                    <td className="flex items-center gap-2 py-2">
                      <button
                        type="button"
                        onClick={() => loadAnalysis(r.file)}
                        className={`rounded-sm border px-1.5 py-0.5 text-[11px] ${
                          selectedAnalysisFile === r.file
                            ? "border-amber-500/60 bg-amber-500/15 text-amber-300"
                            : "border-[var(--border-hairline)] bg-[var(--bg-inset)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                        }`}
                      >
                        Analyze
                      </button>
                      <button
                        type="button"
                        onClick={() => inspectFile(r.file)}
                        className="text-amber-300 underline hover:text-amber-200"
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
              <div className="min-w-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Per-Category Accuracy ({analysis.system_id})
                  </span>
                  <span className="font-mono text-[11px] text-[var(--text-muted)]">{analysis.file}</span>
                </div>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analysis.categories}>
                      <CartesianGrid stroke="#272a30" strokeDasharray="3 3" />
                      <XAxis dataKey="category" stroke="#8a877f" fontSize={10} />
                      <YAxis domain={[0, 100]} stroke="#8a877f" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#0c0d0f",
                          borderColor: "#373b44",
                          color: "#f0ede6",
                          fontSize: 12,
                        }}
                      />
                      <Bar
                        dataKey="accuracy_pct"
                        name="Accuracy %"
                        fill="#14b8a6"
                        radius={[2, 2, 0, 0]}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="min-w-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                    Calibration Reliability Diagram
                  </span>
                  <span className="font-mono tabular-nums text-amber-300">
                    {analysis.ece !== null ? `ECE = ${analysis.ece.toFixed(4)}` : "No confidence score"}
                  </span>
                </div>
                {analysis.reliability_bins.length === 0 ? (
                  <div className="flex h-56 items-center justify-center text-xs text-[var(--text-muted)]">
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
                        <CartesianGrid stroke="#272a30" strokeDasharray="3 3" />
                        <XAxis dataKey="bin" stroke="#8a877f" fontSize={11} />
                        <YAxis domain={[0, 100]} stroke="#8a877f" fontSize={11} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#0c0d0f",
                            borderColor: "#373b44",
                            color: "#f0ede6",
                            fontSize: 12,
                          }}
                        />
                        <Line
                          type="monotone"
                          dataKey="ideal"
                          name="Ideal y=x"
                          stroke="#525763"
                          strokeDasharray="4 4"
                          dot={false}
                          isAnimationActive={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="confidence"
                          name="Predicted Conf %"
                          stroke="#f59e0b"
                          strokeWidth={2}
                          isAnimationActive={false}
                        />
                        <Line
                          type="monotone"
                          dataKey="accuracy"
                          name="Observed Acc %"
                          stroke="#14b8a6"
                          strokeWidth={2}
                          isAnimationActive={false}
                        />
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
        <div className="rounded border border-[var(--border-strong)] bg-[var(--bg-inset)] p-4">
          <div className="mb-2 flex items-center justify-between font-mono text-xs text-[var(--text-secondary)]">
            <span>Raw Benchmark Run JSON Preview</span>
            <button
              type="button"
              onClick={() => setDetailModal(null)}
              className="text-amber-300 hover:underline"
            >
              Close
            </button>
          </div>
          <pre className="max-h-72 overflow-auto font-mono text-[11px] text-[var(--text-primary)]">
            {detailModal}
          </pre>
        </div>
      )}
    </div>
  );
}
