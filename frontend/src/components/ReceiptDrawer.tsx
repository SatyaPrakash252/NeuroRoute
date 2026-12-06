import { useState } from "react";
import { Check, ChevronDown, ChevronUp, Copy, Share2 } from "lucide-react";
import { fetchReceiptShareToken } from "../lib/api";
import type { RouteReceipt } from "../types/generated";

interface ReceiptDrawerProps {
  receipt: RouteReceipt | null;
}

export function ReceiptDrawer({ receipt }: ReceiptDrawerProps) {
  const [open, setOpen] = useState(true);
  const [copied, setCopied] = useState(false);
  const [shared, setShared] = useState(false);

  if (!receipt) return null;

  const copyJson = () => {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(JSON.stringify(receipt, null, 2)).catch(() => {});
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const copyShareLink = async () => {
    try {
      const token = await fetchReceiptShareToken(receipt.request_id);
      const url = `${window.location.origin}/?receipt=${encodeURIComponent(receipt.request_id)}&token=${encodeURIComponent(token)}`;
      await navigator.clipboard.writeText(url);
      setShared(true);
      setTimeout(() => setShared(false), 1800);
    } catch {
      const url = `${window.location.origin}/?receipt=${encodeURIComponent(receipt.request_id)}`;
      await navigator.clipboard.writeText(url).catch(() => {});
      setShared(true);
      setTimeout(() => setShared(false), 1800);
    }
  };

  const latestPlan = receipt.plans[receipt.plans.length - 1];

  return (
    <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)]">
      <div
        role="button"
        tabIndex={0}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setOpen((v) => !v);
          }
        }}
        className="flex flex-wrap cursor-pointer items-center justify-between gap-2 px-4 py-2.5"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-amber-300">
            Route Receipt
          </span>
          <span className="font-mono text-xs tabular-nums text-[var(--text-muted)]">
            #{receipt.request_id}
          </span>
          {latestPlan && (
            <span className="rounded-sm border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[11px] text-amber-300">
              {latestPlan.template_id}
            </span>
          )}
          {receipt.flags.map((f) => (
            <span
              key={f}
              className="rounded-sm border border-[var(--border-strong)] bg-[var(--bg-inset)] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[var(--text-secondary)]"
            >
              {f}
            </span>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              copyShareLink();
            }}
            className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] px-2 py-1 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
            title="Copy shareable URL for this receipt"
          >
            {shared ? <Check className="h-3.5 w-3.5 text-teal-400" /> : <Share2 className="h-3.5 w-3.5" />}
            {shared ? "Link Copied" : "Share Link"}
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              copyJson();
            }}
            className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] px-2 py-1 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-teal-400" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy JSON"}
          </button>
          {open ? (
            <ChevronUp className="h-4 w-4 text-[var(--text-muted)]" />
          ) : (
            <ChevronDown className="h-4 w-4 text-[var(--text-muted)]" />
          )}
        </div>
      </div>

      {open && (
        <div className="space-y-3 border-t border-[var(--border-hairline)] p-4 text-xs">
          {/* Totals & Counterfactual */}
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-2.5">
              <div className="text-[11px] text-[var(--text-secondary)]">Shadow Cost (list prices)</div>
              <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-teal-300">
                ${receipt.totals.shadow_cost.toFixed(6)}
              </div>
            </div>
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-2.5">
              <div className="text-[11px] text-[var(--text-secondary)]">Latency</div>
              <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-amber-300">
                {receipt.totals.latency_ms.toFixed(0)} ms
              </div>
            </div>
            <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-2.5">
              <div className="text-[11px] text-[var(--text-secondary)]">Tokens (in / out)</div>
              <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-[var(--text-primary)]">
                {receipt.totals.tokens_in} / {receipt.totals.tokens_out}
              </div>
            </div>
            {receipt.counterfactual && (
              <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] p-2.5">
                <div className="text-[11px] text-[var(--text-secondary)]">
                  vs Fixed ({receipt.counterfactual.source})
                </div>
                <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-teal-300">
                  {receipt.counterfactual.savings_pct.toFixed(1)}% saved
                </div>
              </div>
            )}
          </div>

          {/* Escalations */}
          {receipt.escalations.length > 0 && (
            <div className="rounded border border-orange-500/40 bg-orange-500/10 p-3">
              <div className="font-mono text-[11px] font-semibold uppercase text-orange-300">
                Escalation Trace
              </div>
              <ul className="mt-1 space-y-1 text-[var(--text-primary)]">
                {receipt.escalations.map((esc, idx) => (
                  <li key={idx} className="font-mono text-[11px] tabular-nums">
                    {esc.from_template} -&gt; {esc.to_template}: {esc.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Node Table */}
          {receipt.node_results.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-[11px] tabular-nums">
                <thead className="border-b border-[var(--border-hairline)] text-[var(--text-secondary)]">
                  <tr>
                    <th className="py-1.5 pr-3 font-medium">Node</th>
                    <th className="py-1.5 pr-3 font-medium">Provider / Model</th>
                    <th className="py-1.5 pr-3 font-medium">Status</th>
                    <th className="py-1.5 pr-3 font-medium">Latency</th>
                    <th className="py-1.5 font-medium">Shadow $</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  {receipt.node_results.map((nr, i) => (
                    <tr key={`${nr.id}-${i}`}>
                      <td className="py-1.5 pr-3 text-amber-300">
                        {nr.id} ({nr.type})
                      </td>
                      <td className="py-1.5 pr-3 text-[var(--text-secondary)]">
                        {nr.provider ? `${nr.provider}:${nr.model_id ?? ""}` : "local"}
                      </td>
                      <td className="py-1.5 pr-3">
                        <span className={nr.status === "success" ? "text-teal-300" : "text-orange-400"}>
                          {nr.status}
                        </span>
                      </td>
                      <td className="py-1.5 pr-3 text-amber-300">{nr.latency_ms.toFixed(0)} ms</td>
                      <td className="py-1.5 text-teal-300">${nr.shadow_cost.toFixed(6)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
