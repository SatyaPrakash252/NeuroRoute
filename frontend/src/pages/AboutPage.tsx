import { ShieldAlert, Cpu, Database } from "lucide-react";

export function AboutPage() {
  const stages = [
    "Ingress + PII Shield",
    "Semantic Cache",
    "Complexity Estimator",
    "Pathway Planner + LinUCB",
    "Async DAG Executor",
    "Calibrated Confidence",
    "VoC Controller",
  ];

  return (
    <div className="space-y-6">
      {/* Architecture Flow */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
          <Cpu className="h-4 w-4" />
          NeuroRoute Architecture Pipeline
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {stages.map((s, i) => (
            <div key={s} className="flex items-center gap-2">
              <span className="rounded-lg border border-sky-500/30 bg-[#090b10] px-3 py-2 font-mono text-xs text-slate-200">
                {s}
              </span>
              {i < stages.length - 1 && <span className="text-sky-400">→</span>}
            </div>
          ))}
        </div>
      </div>

      {/* Disclosure */}
      <div className="rounded-xl border border-[#1f2738] bg-[#10141f] p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
          <Database className="h-4 w-4" />
          Model, API &amp; Dataset Disclosure
        </div>
        <div className="mt-3 grid grid-cols-1 gap-4 text-xs text-slate-300 md:grid-cols-2">
          <div>
            <h3 className="font-semibold text-slate-100">Free-Tier Inference Providers</h3>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              <li>Google AI Studio: Gemini 3.5 Flash-Lite (T1), Gemini 3.5 Flash (T2/V), Gemini 2.5 Flash (T3)</li>
              <li>Groq: GPT-OSS 20B (T1/V), Qwen 3.8 27B (T2), GPT-OSS 120B (T3), Whisper Large V3 (STT)</li>
              <li>OpenRouter: Gemma 4 31B :free (T2), Gemma 4 26B :free (V), Nemotron 3 Ultra :free (T3)</li>
              <li>Local ONNX: all-MiniLM-L6-v2 via FastEmbed (Apache 2.0) + FAISS-cpu + RapidOCR</li>
            </ul>
          </div>
          <div>
            <h3 className="font-semibold text-slate-100">Datasets &amp; Licences</h3>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              <li>GSM8K (MIT) — math/tool routing</li>
              <li>ARC-Challenge (CC BY-SA 4.0) — multi-choice reasoning</li>
              <li>HotpotQA (CC BY-SA 4.0) — multi-hop RAG + corpus</li>
              <li>TriviaQA (CC0 / Public Domain structure) — factual QA</li>
              <li>In-repo High-Risk (30) &amp; Easy FAQ (30) — original (MIT)</li>
            </ul>
          </div>
        </div>
      </div>

      {/* Honest Limitations */}
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
          <ShieldAlert className="h-4 w-4" />
          Honest Limitations
        </div>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-amber-100/90">
          <li>Free-tier providers enforce strict RPM/RPD/TPD caps; heavy bursts trigger automatic failover or degraded notice.</li>
          <li>Dollar costs are indicative &ldquo;shadow $&rdquo; computed from published list prices for equivalent tiers, not actual billing.</li>
          <li>Multimodal OCR/STT support is lightweight and intended for short single-page images or short audio clips.</li>
          <li>Regex-based PII redaction catches structured IDs (email, phone, SSN, card, IP) but does not guarantee 100% recall on unstructured names.</li>
        </ul>
      </div>
    </div>
  );
}
