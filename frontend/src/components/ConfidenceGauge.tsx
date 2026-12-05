import { motion } from "framer-motion";
import type { ConfidenceReport } from "../types/generated";

interface ConfidenceGaugeProps {
  confidence: ConfidenceReport | null;
}

export function ConfidenceGauge({ confidence }: ConfidenceGaugeProps) {
  const val = confidence ? confidence.final : 0;
  const pct = Math.round(val * 100);
  const barColor =
    pct >= 80 ? "bg-teal-500" : pct >= 60 ? "bg-amber-500" : "bg-orange-500";
  const textColor =
    pct >= 80 ? "text-teal-300" : pct >= 60 ? "text-amber-300" : "text-orange-300";

  return (
    <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-3.5">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[11px] font-medium uppercase tracking-wider text-[var(--text-secondary)]">
          Calibrated Confidence
        </span>
        <span
          className={`font-mono text-lg font-semibold tabular-nums ${
            confidence ? textColor : "text-[var(--text-muted)]"
          }`}
        >
          {confidence ? `${pct}%` : "--"}
        </span>
      </div>

      <div className="mt-2 h-2 w-full overflow-hidden rounded-sm bg-[var(--bg-inset)]">
        <motion.div
          className={`h-full ${barColor}`}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.35, ease: "easeOut" }}
        />
      </div>

      {confidence ? (
        <div className="mt-2.5 space-y-1.5">
          <div className="flex items-center justify-between font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
            <span>raw={(confidence.raw * 100).toFixed(0)}%</span>
            <span>{confidence.calibrated ? "isotonic_calibrated" : "uncalibrated"}</span>
          </div>
          <div className="grid grid-cols-2 gap-1.5 pt-0.5">
            {Object.entries(confidence.components).map(([name, score]) => (
              <div
                key={name}
                className="flex items-center justify-between rounded-sm border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-2 py-1 font-mono text-[11px] tabular-nums"
              >
                <span className="truncate text-[var(--text-secondary)]">
                  {name.replace(/_/g, " ")}
                </span>
                <span className="ml-1 text-[var(--text-primary)]">
                  {(score * 100).toFixed(0)}%
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="mt-2 font-mono text-[11px] text-[var(--text-muted)]">
          Awaiting route telemetry
        </div>
      )}
    </div>
  );
}
