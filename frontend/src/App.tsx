import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { MotionConfig } from "framer-motion";
import {
  Activity,
  FlaskConical,
  Info,
  KeyRound,
  Monitor,
  Plug,
  Presentation,
  Swords,
} from "lucide-react";
import { fetchHealth, getApiKey, setApiKey, type EngineStatus } from "./lib/api";
import { subscribeStaticFallback } from "./lib/staticFallback";
import { LiveConsolePage } from "./pages/LiveConsolePage";
import type { PolicyDial } from "./types/generated";

const ArenaPage = lazy(() => import("./pages/ArenaPage").then((m) => ({ default: m.ArenaPage })));
const BenchmarkLabPage = lazy(() =>
  import("./pages/BenchmarkLabPage").then((m) => ({ default: m.BenchmarkLabPage }))
);
const SelfOptimizePage = lazy(() =>
  import("./pages/SelfOptimizePage").then((m) => ({ default: m.SelfOptimizePage }))
);
const GatewayPage = lazy(() =>
  import("./pages/GatewayPage").then((m) => ({ default: m.GatewayPage }))
);
const AboutPage = lazy(() => import("./pages/AboutPage").then((m) => ({ default: m.AboutPage })));

type TabId = "console" | "arena" | "bench" | "optimize" | "gateway" | "about";

const TAB_PATHS: Record<TabId, string> = {
  console: "/",
  arena: "/arena",
  bench: "/bench",
  optimize: "/optimize",
  gateway: "/gateway",
  about: "/about",
};

function tabFromPathname(pathname: string): TabId {
  const clean = pathname.replace(/\/+$/, "") || "/";
  const hit = (Object.entries(TAB_PATHS) as [TabId, string][]).find(([, p]) => p === clean);
  return hit ? hit[0] : "console";
}

const TABS: { id: TabId; label: string; icon: typeof Monitor; shortcut: string }[] = [
  { id: "console", label: "Live Console", icon: Monitor, shortcut: "1" },
  { id: "arena", label: "Arena", icon: Swords, shortcut: "2" },
  { id: "bench", label: "Benchmark Lab", icon: FlaskConical, shortcut: "3" },
  { id: "optimize", label: "Self-Optimize", icon: Activity, shortcut: "4" },
  { id: "gateway", label: "Gateway", icon: Plug, shortcut: "5" },
  { id: "about", label: "About", icon: Info, shortcut: "6" },
];

function RouteEmblem() {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect
        width="32"
        height="32"
        rx="4"
        fill="#17191c"
        stroke="#373b44"
        strokeWidth="1.5"
      />
      <path
        d="M7 16h6l4-7h8M13 16l4 7h8"
        stroke="#f59e0b"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="7" cy="16" r="2.2" fill="#f0ede6" />
      <circle cx="17" cy="9" r="2" fill="#f59e0b" />
      <circle cx="25" cy="9" r="2" fill="#14b8a6" />
      <circle cx="17" cy="23" r="2" fill="#8a877f" />
      <circle cx="25" cy="23" r="2" fill="#8a877f" />
    </svg>
  );
}

export default function App() {
  const [tab, setTab] = useState<TabId>(() =>
    typeof window !== "undefined" ? tabFromPathname(window.location.pathname) : "console"
  );
  const [policy, setPolicy] = useState<PolicyDial>({ quality_bias: 0.5 });

  const selectTab = useCallback((next: TabId) => {
    setTab(next);
    if (typeof window !== "undefined") {
      const target = TAB_PATHS[next];
      if (window.location.pathname !== target) {
        window.history.pushState(null, "", target);
      }
    }
  }, []);

  useEffect(() => {
    const onPop = () => setTab(tabFromPathname(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  const [presenterMode, setPresenterMode] = useState(false);
  const [showKeyInput, setShowKeyInput] = useState(false);
  const [apiKeyDraft, setApiKeyDraft] = useState(() => getApiKey());
  const [hasKey, setHasKey] = useState(() => Boolean(getApiKey()));
  const [engineStatus, setEngineStatus] = useState<EngineStatus>("checking");
  const [healthyProviders, setHealthyProviders] = useState<string | null>(null);
  const [wakeEpoch, setWakeEpoch] = useState(0);

  useEffect(() => {
    const activeTab = TABS.find((t) => t.id === tab);
    document.title = `${activeTab?.label ?? "Console"} — NeuroRoute Inference Router`;
  }, [tab]);

  const probeEngine = useCallback(async () => {
    try {
      const h = await fetchHealth(15000);
      const healthyCount = h.providers.filter((p) => p.healthy).length;
      setHealthyProviders(`${healthyCount}/${h.providers.length}`);
      setEngineStatus((prev) => {
        if (prev !== "online") setWakeEpoch((e) => e + 1);
        return "online";
      });
      return true;
    } catch {
      return false;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let attempt = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const tick = async () => {
      const ok = await probeEngine();
      if (cancelled || ok) return;
      attempt += 1;
      if (attempt >= 20) {
        setEngineStatus("offline");
        return;
      }
      setEngineStatus("waking");
      timer = setTimeout(tick, 4000);
    };
    tick();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [probeEngine]);

  useEffect(() => {
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = subscribeStaticFallback((active) => {
      if (!active) return;
      setEngineStatus((prev) => {
        if (prev !== "online") return prev;
        if (!retryTimer) {
          retryTimer = setTimeout(() => {
            retryTimer = undefined;
            probeEngine();
          }, 8000);
        }
        return "waking";
      });
    });
    return () => {
      unsubscribe();
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [probeEngine]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        e.target instanceof HTMLSelectElement
      ) {
        return;
      }
      const match = TABS.find((t) => t.shortcut === e.key);
      if (match) selectTab(match.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectTab]);

  return (
    <MotionConfig reducedMotion="user">
      <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
        {/* Instrument Top Strip */}
        <header className="sticky top-0 z-30 border-b border-[var(--border-hairline)] bg-[var(--bg-canvas)]/95 backdrop-blur-sm">
          <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5">
            <div className="flex items-center gap-2.5">
              <RouteEmblem />
              <div>
                <div className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
                  NeuroRoute
                </div>
                <div className="font-mono text-[11px] text-[var(--text-muted)]">
                  INFERENCE PATHWAY ROUTER
                </div>
              </div>
            </div>

            <nav aria-label="Primary views" className="flex flex-wrap items-center gap-1">
              {TABS.map((t) => {
                const Icon = t.icon;
                const active = tab === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    aria-current={active ? "page" : undefined}
                    onClick={() => selectTab(t.id)}
                    className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "border-amber-500/60 bg-amber-500/15 text-amber-300"
                        : "border-transparent text-[var(--text-secondary)] hover:border-[var(--border-hairline)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{t.label}</span>
                    <kbd className="hidden font-mono text-[10px] text-[var(--text-muted)] sm:inline">
                      {t.shortcut}
                    </kbd>
                  </button>
                );
              })}
            </nav>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setEngineStatus("checking");
                  probeEngine().then((ok) => {
                    if (!ok) setEngineStatus("waking");
                  });
                }}
                className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 font-mono text-[11px] transition-colors ${
                  engineStatus === "online"
                    ? "border-teal-500/40 bg-teal-500/10 text-teal-300"
                    : engineStatus === "waking" || engineStatus === "checking"
                    ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                    : "border-orange-500/40 bg-orange-500/10 text-orange-300"
                }`}
                title="Cloud inference engine connection status (click to re-check)"
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    engineStatus === "online"
                      ? "bg-teal-400"
                      : engineStatus === "waking" || engineStatus === "checking"
                      ? "animate-pulse bg-amber-400"
                      : "bg-orange-400"
                  }`}
                />
                {engineStatus === "online"
                  ? `Engine ${healthyProviders ?? "Online"}`
                  : engineStatus === "waking"
                  ? "Waking API · Replay Ready"
                  : engineStatus === "checking"
                  ? "Connecting..."
                  : "Replay Archive Ready"}
              </button>

              {showKeyInput ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    setApiKey(apiKeyDraft);
                    setHasKey(Boolean(apiKeyDraft.trim()));
                    setShowKeyInput(false);
                  }}
                  className="flex items-center gap-1.5"
                >
                  <input
                    type="password"
                    aria-label="Gateway API key"
                    value={apiKeyDraft}
                    onChange={(e) => setApiKeyDraft(e.target.value)}
                    placeholder="NEUROROUTE_API_KEY"
                    className="w-36 rounded border border-[var(--border-strong)] bg-[var(--bg-inset)] px-2 py-1 font-mono text-xs text-[var(--text-primary)] focus:border-amber-400 focus:outline-none"
                  />
                  <button
                    type="submit"
                    className="rounded bg-amber-500 px-2.5 py-1 text-xs font-semibold text-[#111214] hover:bg-amber-400"
                  >
                    Save
                  </button>
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setShowKeyInput(true)}
                  className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs transition-colors ${
                    hasKey
                      ? "border-teal-500/50 bg-teal-500/10 text-teal-300"
                      : "border-[var(--border-hairline)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                  }`}
                  title="Set gateway NEUROROUTE_API_KEY for authenticated backends"
                >
                  <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
                  {hasKey ? "Key Set" : "API Key"}
                </button>
              )}

              <button
                type="button"
                aria-pressed={presenterMode}
                onClick={() => setPresenterMode((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs transition-colors ${
                  presenterMode
                    ? "border-amber-500/60 bg-amber-500/15 text-amber-300"
                    : "border-[var(--border-hairline)] text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                }`}
                title="Toggle large-type presenter mode"
              >
                <Presentation className="h-3.5 w-3.5" aria-hidden="true" />
                {presenterMode ? "Presenter On" : "Presenter"}
              </button>
            </div>
          </div>
        </header>

        {/* Main Workspace */}
        <main className="mx-auto max-w-[1440px] px-4 py-4">
          <Suspense
            fallback={
              <div className="rounded border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-8 text-center font-mono text-xs text-[var(--text-secondary)]">
                Loading view...
              </div>
            }
          >
            {tab === "console" && (
              <LiveConsolePage
                policy={policy}
                presenterMode={presenterMode}
                engineStatus={engineStatus}
              />
            )}
            {tab === "arena" && <ArenaPage policy={policy} engineStatus={engineStatus} />}
            {tab === "bench" && (
              <BenchmarkLabPage wakeEpoch={wakeEpoch} engineStatus={engineStatus} />
            )}
            {tab === "optimize" && (
              <SelfOptimizePage policy={policy} onPolicyChange={setPolicy} wakeEpoch={wakeEpoch} />
            )}
            {tab === "gateway" && <GatewayPage wakeEpoch={wakeEpoch} />}
            {tab === "about" && <AboutPage />}
          </Suspense>
        </main>
      </div>
    </MotionConfig>
  );
}
