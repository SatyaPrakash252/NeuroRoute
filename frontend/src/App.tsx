import { useEffect, useState } from "react";
import {
  Activity,
  FlaskConical,
  Info,
  Monitor,
  Plug,
  Presentation,
  Swords,
  Zap,
} from "lucide-react";
import { AboutPage } from "./pages/AboutPage";
import { ArenaPage } from "./pages/ArenaPage";
import { BenchmarkLabPage } from "./pages/BenchmarkLabPage";
import { GatewayPage } from "./pages/GatewayPage";
import { LiveConsolePage } from "./pages/LiveConsolePage";
import { SelfOptimizePage } from "./pages/SelfOptimizePage";
import type { PolicyDial } from "./types/generated";

type TabId = "console" | "arena" | "bench" | "optimize" | "gateway" | "about";

const TABS: { id: TabId; label: string; icon: typeof Monitor; shortcut: string }[] = [
  { id: "console", label: "Live Console", icon: Monitor, shortcut: "1" },
  { id: "arena", label: "Arena", icon: Swords, shortcut: "2" },
  { id: "bench", label: "Benchmark Lab", icon: FlaskConical, shortcut: "3" },
  { id: "optimize", label: "Self-Optimize", icon: Activity, shortcut: "4" },
  { id: "gateway", label: "Gateway", icon: Plug, shortcut: "5" },
  { id: "about", label: "About", icon: Info, shortcut: "6" },
];

export default function App() {
  const [tab, setTab] = useState<TabId>("console");
  const [policy, setPolicy] = useState<PolicyDial>({ quality_bias: 0.5 });
  const [presenterMode, setPresenterMode] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement
      ) {
        return;
      }
      const match = TABS.find((t) => t.shortcut === e.key);
      if (match) setTab(match.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="min-h-screen bg-[#090b10] text-slate-100">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[#1f2738] bg-[#090b10]/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/20 text-sky-400">
              <Zap className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight text-slate-100">
                NeuroRoute
              </div>
              <div className="text-[11px] text-slate-400">
                Self-Optimizing AI Inference Mission Control
              </div>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/40"
                      : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-200"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                </button>
              );
            })}
          </nav>

          <button
            type="button"
            onClick={() => setPresenterMode((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs transition ${
              presenterMode
                ? "border-sky-400 bg-sky-500/15 text-sky-300"
                : "border-slate-700 text-slate-300 hover:bg-slate-800"
            }`}
            title="Toggle large-type presenter mode"
          >
            <Presentation className="h-3.5 w-3.5" />
            {presenterMode ? "Presenter On" : "Presenter"}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-4 py-6">
        {tab === "console" && (
          <LiveConsolePage policy={policy} presenterMode={presenterMode} />
        )}
        {tab === "arena" && <ArenaPage policy={policy} />}
        {tab === "bench" && <BenchmarkLabPage />}
        {tab === "optimize" && (
          <SelfOptimizePage policy={policy} onPolicyChange={setPolicy} />
        )}
        {tab === "gateway" && <GatewayPage />}
        {tab === "about" && <AboutPage />}
      </main>
    </div>
  );
}
