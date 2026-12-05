import { useMemo } from "react";
import ReactFlow, {
  Background,
  Controls,
  MarkerType,
  Position,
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
  idle: "#373b44",
  pending: "#525763",
  running: "#f59e0b",
  success: "#14b8a6",
  error: "#f97316",
  timeout: "#f97316",
  skipped: "#525763",
};

export function DagFlow({ nodes, results, activeNodeIds, isReplayed }: DagFlowProps) {
  const { rfNodes, rfEdges } = useMemo(() => {
    const resultMap = new Map<string, NodeResult>();
    for (const r of results) {
      resultMap.set(r.id, r);
    }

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
          sourcePosition: Position.Right,
          targetPosition: Position.Left,
          position: { x: 32 + depth * 220, y: 36 + idx * 102 },
          data: {
            label: (
              <div className="text-left">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[11px] font-semibold uppercase tracking-wide text-amber-300">
                    {n.type}
                  </span>
                  {n.tier && (
                    <span className="rounded border border-[#272a30] bg-[#0c0d0f] px-1.5 py-0.5 font-mono text-[10px] text-[#f0ede6]">
                      {n.tier}
                    </span>
                  )}
                </div>
                <div className="mt-1 font-mono text-[11px] text-[#aba8a0]">{n.id}</div>
                {res && (
                  <div className="mt-1.5 flex items-center gap-3 font-mono text-[10px] tabular-nums">
                    <span className="text-amber-300">{res.latency_ms.toFixed(0)}ms</span>
                    <span className="text-teal-300">${res.shadow_cost.toFixed(5)}</span>
                  </div>
                )}
                {isActive && (
                  <div className="mt-1 font-mono text-[10px] uppercase tracking-wider text-amber-400">
                    active
                  </div>
                )}
              </div>
            ),
          },
          style: {
            background: "#17191c",
            color: "#f0ede6",
            border: `1.5px solid ${borderColor}`,
            borderRadius: "4px",
            padding: "8px 10px",
            width: 184,
            boxShadow: "none",
          },
        });
      });
    }

    const builtEdges: Edge[] = [];
    for (const n of nodes) {
      for (const dep of n.depends_on) {
        const edgeActive = activeNodeIds.includes(n.id);
        builtEdges.push({
          id: `${dep}->${n.id}`,
          source: dep,
          target: n.id,
          type: "smoothstep",
          animated: edgeActive,
          style: {
            stroke: edgeActive ? "#f59e0b" : "#525763",
            strokeWidth: edgeActive ? 2 : 1.5,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: edgeActive ? "#f59e0b" : "#525763",
          },
        });
      }
    }

    return { rfNodes: builtNodes, rfEdges: builtEdges };
  }, [nodes, results, activeNodeIds]);

  if (nodes.length === 0) {
    return (
      <div className="flex h-72 items-center justify-center rounded border border-dashed border-[var(--border-hairline)] bg-[var(--bg-inset)] px-6 text-center text-xs text-[var(--text-secondary)]">
        {isReplayed
          ? "Replayed from stored benchmark run without node graph metadata. Inspect the Route Receipt below for cost, latency, and source commit."
          : "Select a preset or submit a prompt to trace the execution DAG pathway."}
      </div>
    );
  }

  return (
    <div className="h-72 w-full overflow-hidden rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)]">
      <ReactFlow nodes={rfNodes} edges={rfEdges} fitView proOptions={{ hideAttribution: true }}>
        <Background color="#272a30" gap={20} size={1} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
