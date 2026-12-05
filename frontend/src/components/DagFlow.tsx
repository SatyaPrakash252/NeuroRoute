import { useMemo } from "react";
import ReactFlow, {
  Background,
  Controls,
  MarkerType,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import type { DAGNode, NodeResult, NodeStatus } from "../types/generated";

interface DagFlowProps {
  nodes: DAGNode[];
  results: NodeResult[];
  activeNodeIds: string[];
  isReplayed?: boolean;
}

const STATUS_BORDER: Record<NodeStatus | "idle", string> = {
  idle: "#334155",
  pending: "#475569",
  running: "#38bdf8",
  success: "#10b981",
  error: "#ef4444",
  timeout: "#ef4444",
  skipped: "#64748b",
};

export function DagFlow({ nodes, results, activeNodeIds, isReplayed }: DagFlowProps) {
  const { rfNodes, rfEdges } = useMemo(() => {
    const resultMap = new Map<string, NodeResult>();
    for (const r of results) {
      resultMap.set(r.id, r);
    }

    // Simple topological depth calculation for horizontal layout
    const depthMap = new Map<string, number>();
    const calcDepth = (id: string, visited = new Set<string>()): number => {
      if (depthMap.has(id)) return depthMap.get(id)!;
      if (visited.has(id)) return 0;
      visited.add(id);
      const node = nodes.find((n) => n.id === id);
      if (!node || node.depends_on.length === 0) {
        depthMap.set(id, 0);
        return 0;
      }
      const d = 1 + Math.max(...node.depends_on.map((dep) => calcDepth(dep, visited)));
      depthMap.set(id, d);
      return d;
    };
    for (const n of nodes) calcDepth(n.id);

    const byDepth = new Map<number, DAGNode[]>();
    for (const n of nodes) {
      const d = depthMap.get(n.id) ?? 0;
      const arr = byDepth.get(d) ?? [];
      arr.push(n);
      byDepth.set(d, arr);
    }

    const builtNodes: Node[] = [];
    for (const [depth, layerNodes] of byDepth.entries()) {
      layerNodes.forEach((n, idx) => {
        const res = resultMap.get(n.id);
        const isActive = activeNodeIds.includes(n.id);
        const status: NodeStatus | "idle" = isActive
          ? "running"
          : res?.status ?? "idle";
        const borderColor = STATUS_BORDER[status];

        builtNodes.push({
          id: n.id,
          position: { x: 40 + depth * 230, y: 40 + idx * 105 },
          data: {
            label: (
              <div className="text-left">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold uppercase tracking-wide text-sky-300">
                    {n.type}
                  </span>
                  {n.tier && (
                    <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-200">
                      {n.tier}
                    </span>
                  )}
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-300">{n.id}</div>
                {res && (
                  <div className="mt-1.5 flex items-center gap-2 font-mono text-[10px]">
                    <span className="text-amber-400">{res.latency_ms.toFixed(0)}ms</span>
                    <span className="text-emerald-400">${res.shadow_cost.toFixed(5)}</span>
                  </div>
                )}
                {isActive && (
                  <div className="mt-1 font-mono text-[10px] text-sky-400 animate-pulse">
                    executing...
                  </div>
                )}
              </div>
            ),
          },
          style: {
            background: "#10141f",
            color: "#f1f5f9",
            border: `2px solid ${borderColor}`,
            borderRadius: "10px",
            padding: "8px 12px",
            width: 185,
            boxShadow: isActive ? "0 0 18px rgba(56,189,248,0.35)" : "none",
          },
        });
      });
    }

    const builtEdges: Edge[] = [];
    for (const n of nodes) {
      for (const dep of n.depends_on) {
        builtEdges.push({
          id: `${dep}->${n.id}`,
          source: dep,
          target: n.id,
          animated: activeNodeIds.includes(n.id),
          style: { stroke: "#38bdf8", strokeWidth: 1.8 },
          markerEnd: { type: MarkerType.ArrowClosed, color: "#38bdf8" },
        });
      }
    }

    return { rfNodes: builtNodes, rfEdges: builtEdges };
  }, [nodes, results, activeNodeIds]);

  if (nodes.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-xl border border-dashed border-slate-800 bg-[#0d111a] px-6 text-center text-sm text-slate-400">
        {isReplayed
          ? "Replayed from stored benchmark run (no live node execution). Inspect the Route Receipt below for recorded cost, latency, and source commit."
          : "Submit a query or click a Demo Query above to watch the execution DAG build live."}
      </div>
    );
  }

  return (
    <div className="h-64 w-full overflow-hidden rounded-xl border border-[#1f2738] bg-[#0b0e15]">
      <ReactFlow nodes={rfNodes} edges={rfEdges} fitView proOptions={{ hideAttribution: true }}>
        <Background color="#1e293b" gap={18} />
        <Controls className="!bg-[#10141f] !border-[#1f2738]" />
      </ReactFlow>
    </div>
  );
}
