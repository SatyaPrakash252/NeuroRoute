import { useState } from "react";
import { Check, ChevronDown, ChevronUp, Copy, Share2 } from "lucide-react";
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
    navigator.clipboard.writeText(JSON.stringify(receipt, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const copyShareLink = () => {
    const url = `${window.location.origin}/?receipt=${encodeURIComponent(receipt.request_id)}`;
    navigator.clipboard.writeText(url);
    setShared(true);
    setTimeout(() => setShared(false), 1800);
  };

  const latestPlan = receipt.plans[receipt.plans.length - 1];

  return (
    <div className="rounded-xl border border-[#1f2738] bg-[#10141f]">
      <div
        role="button"
        tabIndex={0}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => e.key === "Enter" && setOpen((v) => !v)}
        className="flex cursor-pointer items-center justify-between px-4 py-3"
      >
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-sky-400">
            Route Receipt
          </span>
          <span className="font-mono text-xs text-slate-400">#{receipt.request_id}</span>
          {latestPlan && (
            <span className="rounded bg-sky-500/15 px-2 py-0.5 font-mono text-xs text-sky-300">
              {latestPlan.template_id}
            </span>
          )}
          {receipt.flags.map((f) => (
            <span
              key={f}
              className="rounded bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] text-amber-300"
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
            className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-xs text-slate-300 hover:bg-slate-800"
            title="Copy shareable URL for this receipt"
          >
            {shared ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Share2 className="h-3.5 w-3.5" />}
            {shared ? "Link Copied" : "Share Link"}
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              copyJson();
            }}
            className="inline-flex items-center gap-1 rounded border border-slate-700 px-2 py-1 text-xs text-slate-300 hover:bg-slate-800"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy JSON"}
          </button>
          {open ? <ChevronUp className="h-4 w-4 text-slate-400" /> : <ChevronDown className="h-4 w-4 text-slate-400" />}
        </div>
      </div>

      {open && (
        <div className="space-y-4 border-t border-[#1f2738] p-4 text-xs">
          {/* Totals & Counterfactual */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg bg-[#0b0e15] p-3">
              <div className="text-slate-400">Shadow Cost (indicative)</div>
              <div className="mt-1 font-mono text-base font-semibold text-emerald-400">
                ${receipt.totals.shadow_cost.toFixed(6)}
              </div>
            </div>
            <div className="rounded-lg bg-[#0b0e15] p-3">
              <div className="text-slate-400">Latency</div>
              <div className="mt-1 font-mono text-base font-semibold text-amber-400">
                {receipt.totals.latency_ms.toFixed(0)} ms
              </div>
            </div>
            <div className="rounded-lg bg-[#0b0e15] p-3">
              <div className="text-slate-400">Tokens (in / out)</div>
              <div className="mt-1 font-mono text-base font-semibold text-slate-200">
                {receipt.totals.tokens_in} / {receipt.totals.tokens_out}
              </div>
            </div>
            {receipt.counterfactual && (
              <div className="rounded-lg bg-[#0b0e15] p-3">
                <div className="text-slate-400">
                  vs Fixed ({receipt.counterfactual.source})
                </div>
                <div className="mt-1 font-mono text-base font-semibold text-emerald-400">
                  {receipt.counterfactual.savings_pct.toFixed(1)}% saved
                </div>
              </div>
            )}
          </div>

          {/* Escalations */}
          {receipt.escalations.length > 0 && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
              <div className="font-semibold text-amber-300">Escalation Trace</div>
              <ul className="mt-1 space-y-1 text-slate-200">
                {receipt.escalations.map((esc, idx) => (
                  <li key={idx} className="font-mono text-[11px]">
                    {esc.from_template} → {esc.to_template}: {esc.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Node Table */}
          {receipt.node_results.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-1.5 pr-3">Node</th>
                    <th className="py-1.5 pr-3">Provider / Model</th>
                    <th className="py-1.5 pr-3">Status</th>
                    <th className="py-1.5 pr-3">Latency</th>
                    <th className="py-1.5">Shadow $</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {receipt.node_results.map((nr, i) => (
                    <tr key={`${nr.id}-${i}`}>
                      <td className="py-1.5 pr-3 text-sky-300">{nr.id} ({nr.type})</td>
                      <td className="py-1.5 pr-3 text-slate-300">
                        {nr.provider ? `${nr.provider}:${nr.model_id ?? ""}` : "local"}
                      </td>
                      <td className="py-1.5 pr-3">
                        <span className={nr.status === "success" ? "text-emerald-400" : "text-rose-400"}>
                          {nr.status}
                        </span>
                      </td>
                      <td className="py-1.5 pr-3 text-amber-300">{nr.latency_ms.toFixed(0)} ms</td>
                      <td className="py-1.5 text-emerald-300">${nr.shadow_cost.toFixed(6)}</td>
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
