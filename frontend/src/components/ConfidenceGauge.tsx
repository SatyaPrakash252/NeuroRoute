import { motion } from "framer-motion";
import type { ConfidenceReport } from "../types/generated";

interface ConfidenceGaugeProps {
  confidence: ConfidenceReport | null;
}

export function ConfidenceGauge({ confidence }: ConfidenceGaugeProps) {
  const val = confidence ? confidence.final : 0;
  const pct = Math.round(val * 100);
  const color =
    pct >= 80 ? "bg-emerald-500" : pct >= 60 ? "bg-amber-500" : "bg-rose-500";
  const textColor =
    pct >= 80 ? "text-emerald-400" : pct >= 60 ? "text-amber-400" : "text-rose-400";

  return (
    <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
          Calibrated Confidence
        </span>
        <span className={`font-mono text-xl font-bold ${confidence ? textColor : "text-slate-500"}`}>
          {confidence ? `${pct}%` : "--"}
        </span>
      </div>

      <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
        <motion.div
          className={`h-full ${color}`}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.45, ease: "easeOut" }}
        />
      </div>

      {confidence && (
        <div className="mt-3 space-y-1.5">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span>Raw: {(confidence.raw * 100).toFixed(0)}%</span>
            <span>{confidence.calibrated ? "Isotonic Calibrated" : "Uncalibrated"}</span>
          </div>
          <div className="grid grid-cols-2 gap-1.5 pt-1">
            {Object.entries(confidence.components).map(([name, score]) => (
              <div
                key={name}
                className="flex items-center justify-between rounded bg-[#0b0e15] px-2 py-1 font-mono text-[11px]"
              >
                <span className="truncate text-slate-400">{name.replace(/_/g, " ")}</span>
                <span className="ml-1 text-slate-200">{(score * 100).toFixed(0)}%</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
