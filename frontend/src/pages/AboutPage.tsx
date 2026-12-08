import { Cpu, Database, ExternalLink, ShieldAlert } from "lucide-react";

export function AboutPage() {
  const stages = [
    { step: "01", name: "Ingress + PII Shield" },
    { step: "02", name: "Semantic Cache" },
    { step: "03", name: "Complexity Estimator" },
    { step: "04", name: "Pathway Planner + LinUCB" },
    { step: "05", name: "Async DAG Executor" },
    { step: "06", name: "Calibrated Confidence" },
    { step: "07", name: "VoC Controller" },
  ];

  const links = [
    { label: "Live Web App", href: "https://neuroroute-snh26.netlify.app" },
    { label: "GitHub Repository", href: "https://github.com/SatyaPrakash252/NeuroRoute" },
    { label: "API Docs (Swagger)", href: "https://neuroroute-api-kt7z.onrender.com/docs" },
    {
      label: "Submission Deck (PDF)",
      href: "https://github.com/SatyaPrakash252/NeuroRoute/blob/main/deck/NeuroRoute_SNH26.pdf",
    },
  ];

  return (
    <div className="space-y-4">
      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="font-mono text-xs font-semibold uppercase tracking-wider text-amber-300">
          SNH&apos;26 · Problem SNH-AI-02 · Project Links &amp; Repository
        </div>
        <div className="mt-2.5 flex flex-wrap gap-2">
          {links.map((item) => (
            <a
              key={item.label}
              href={item.href}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded border border-[var(--border-strong)] bg-[var(--bg-inset)] px-3 py-1.5 font-mono text-xs text-[var(--text-primary)] hover:border-amber-500/60 hover:text-amber-300"
            >
              <span>{item.label}</span>
              <ExternalLink className="h-3 w-3 text-[var(--text-muted)]" aria-hidden="true" />
            </a>
          ))}
        </div>
      </div>
      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
          <Cpu className="h-4 w-4 text-amber-400" aria-hidden="true" />
          Inference Pipeline Stages
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
          {stages.map((s) => (
            <div
              key={s.step}
              className="rounded border border-[var(--border-hairline)] bg-[var(--bg-inset)] px-2.5 py-2 font-mono text-xs"
            >
              <div className="text-[10px] text-amber-300">{s.step}</div>
              <div className="mt-0.5 text-[var(--text-primary)]">{s.name}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4">
        <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
          <Database className="h-4 w-4 text-amber-400" aria-hidden="true" />
          Model, API &amp; Dataset Disclosure
        </div>
        <div className="mt-3 grid grid-cols-1 gap-4 text-xs text-[var(--text-secondary)] md:grid-cols-2">
          <div>
            <h2 className="font-mono text-xs font-semibold uppercase text-[var(--text-primary)]">
              Free-Tier Inference Providers
            </h2>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              <li>Google AI Studio: Gemini 3.5 Flash-Lite (T1), Gemini 3.5 Flash (T2/V), Gemini 2.5 Flash (T3)</li>
              <li>Groq: GPT-OSS 20B (T1/V), Qwen 3.8 27B (T2), GPT-OSS 120B (T3), Whisper Large V3 (STT)</li>
              <li>OpenRouter: Gemma 4 31B :free (T2), Gemma 4 26B :free (V), Nemotron 3 Ultra :free (T3)</li>
              <li>Local ONNX: all-MiniLM-L6-v2 via FastEmbed (Apache 2.0) + FAISS-cpu + RapidOCR</li>
            </ul>
          </div>
          <div>
            <h2 className="font-mono text-xs font-semibold uppercase text-[var(--text-primary)]">
              Datasets &amp; Licences
            </h2>
            <ul className="mt-1.5 list-disc space-y-1 pl-4">
              <li>GSM8K (MIT) — math/tool routing</li>
              <li>ARC-Challenge (CC BY-SA 4.0) — multi-choice reasoning</li>
              <li>HotpotQA (CC BY-SA 4.0) — multi-hop RAG + corpus</li>
              <li>TriviaQA (CC0 / Public Domain structure) — factual QA</li>
              <li>In-repo High-Risk (30) &amp; Easy FAQ (30) — original (MIT)</li>
            </ul>
          </div>
        </div>
      </div>

      <div className="rounded border border-orange-500/40 bg-orange-500/10 p-4">
        <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-wider text-orange-300">
          <ShieldAlert className="h-4 w-4" aria-hidden="true" />
          Honest Limitations
        </div>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-[var(--text-primary)]">
          <li>Free-tier providers enforce strict RPM/RPD/TPD caps; bursts trigger automatic failover or 429 guidance.</li>
          <li>Dollar figures are shadow costs at published list prices (backend/pricing.yaml), not live free-tier spend.</li>
          <li>Multimodal OCR/STT support is limited to short images or short audio clips via /api/upload.</li>
          <li>Regex PII redaction catches structured IDs (email, phone, SSN, card, IP) but does not guarantee 100% recall on unstructured names.</li>
        </ul>
      </div>
    </div>
  );
}
