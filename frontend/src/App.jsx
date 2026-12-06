import React, { Suspense, lazy, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Clock,
  Database,
  Menu,
  MessageSquare,
  Network,
  PlusCircle,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { WorkspaceProvider, useWorkspace } from "./context/WorkspaceContext";
import { ToastProvider, useToast } from "./components/ToastProvider";
import { CommandPalette } from "./components/CommandPalette";
import { Kbd, MemoryMeshLogo, SkeletonList } from "./components/UiPrimitives";
import { MemoryChatPage } from "./pages/MemoryChatPage";

const MemoryInputPage = lazy(() =>
  import("./pages/MemoryInputPage").then((m) => ({ default: m.MemoryInputPage }))
);
const MemoryExplorerPage = lazy(() =>
  import("./pages/MemoryExplorerPage").then((m) => ({ default: m.MemoryExplorerPage }))
);
const ConflictExplorerPage = lazy(() =>
  import("./pages/ConflictExplorerPage").then((m) => ({ default: m.ConflictExplorerPage }))
);
const MemoryTimelinePage = lazy(() =>
  import("./pages/MemoryTimelinePage").then((m) => ({ default: m.MemoryTimelinePage }))
);
const MemoryGraphPage = lazy(() =>
  import("./pages/MemoryGraphPage").then((m) => ({ default: m.MemoryGraphPage }))
);

const NAV_GROUPS = [
  {
    group: "Workspace",
    items: [
      { path: "/chat", label: "Memory Chat", icon: MessageSquare },
      { path: "/input", label: "Add Memory", icon: PlusCircle },
      { path: "/memories", label: "Memory Explorer", icon: Database },
    ],
  },
  {
    group: "Intelligence",
    items: [
      { path: "/conflicts", label: "Conflict Resolution", icon: AlertTriangle },
      { path: "/timeline", label: "Timeline", icon: Clock },
      { path: "/graph", label: "Knowledge Graph", icon: Network },
    ],
  },
];

const ROUTE_META = {
  "/chat": {
    title: "Memory Chat",
    subtitle: "Grounded temporal Q&A backed by SQLite provenance",
  },
  "/input": {
    title: "Add Memory",
    subtitle: "Extract structured claims and resolve contradictions",
  },
  "/memories": {
    title: "Memory Explorer",
    subtitle: "Search stored knowledge records and inspect lineage",
  },
  "/conflicts": {
    title: "Conflict Resolution",
    subtitle: "Review contradicting facts and record resolution rules",
  },
  "/timeline": {
    title: "Timeline",
    subtitle: "Chronological evolution of attributes per entity",
  },
  "/graph": {
    title: "Knowledge Graph",
    subtitle: "Interactive entity, memory, source, and conflict topology",
  },
};

function AppShell() {
  const { route, navigate, analytics, health, refreshStats } = useWorkspace();
  const { notify } = useToast();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const mobileCloseBtnRef = useRef(null);
  const mobileOpenBtnRef = useRef(null);

  const meta = ROUTE_META[route] || { title: "MemoryMesh", subtitle: "Temporal AI Memory" };

  // Dynamic SPA document title (WCAG 2.4.2 Page Titled)
  useEffect(() => {
    document.title = `${meta.title} | MemoryMesh`;
  }, [meta.title]);

  // Mobile navigation drawer keyboard escape & focus return
  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    requestAnimationFrame(() => mobileCloseBtnRef.current?.focus());
    const onKey = (e) => {
      if (e.key === "Escape") {
        setMobileMenuOpen(false);
        requestAnimationFrame(() => mobileOpenBtnRef.current?.focus());
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileMenuOpen]);

  // Global Ctrl+K / Cmd+K shortcut for Command Palette
  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        // Don't hijack if another blocking modal dialog is currently open
        const openModal = document.querySelector("dialog:modal");
        if (openModal && !paletteOpen) {
          return;
        }
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [paletteOpen]);

  const handleNavClick = (e, path) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) {
      return;
    }
    e.preventDefault();
    navigate(path);
    setMobileMenuOpen(false);
  };

  const handleWorkspaceRefresh = () => {
    setRefreshing(true);
    refreshStats();
    notify({ title: "Workspace telemetry synced", tone: "info", durationMs: 2600 });
    setTimeout(() => setRefreshing(false), 450);
  };

  const renderSidebarBody = () => (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="px-3 pt-3 pb-1">
        <button
          type="button"
          onClick={() => {
            setMobileMenuOpen(false);
            setPaletteOpen(true);
          }}
          className="w-full flex items-center justify-between gap-2 rounded-[8px] border border-[#252b3b] bg-[#090a0f] px-2.5 py-1.5 text-xs text-[#8a94aa] hover:border-[#3b435c] hover:text-[#f1f4f9] transition-colors min-h-[34px]"
        >
          <span className="flex items-center gap-2 min-w-0">
            <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span className="truncate">Command palette…</span>
          </span>
          <Kbd>Ctrl K</Kbd>
        </button>
      </div>

      <nav aria-label="Primary" className="flex-1 overflow-y-auto px-3 py-3 space-y-5">
        {NAV_GROUPS.map((sec) => (
          <div key={sec.group}>
            <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#78829a]">
              {sec.group}
            </div>
            <ul className="space-y-0.5">
              {sec.items.map(({ path, label, icon: Icon }) => {
                const active = route === path;
                return (
                  <li key={path}>
                    <a
                      href={path}
                      aria-current={active ? "page" : undefined}
                      onClick={(e) => handleNavClick(e, path)}
                      className={`mm-nav-link relative flex items-center justify-between gap-2 rounded-[8px] border px-2.5 py-1.5 text-[13px] font-medium transition-colors min-h-[34px] ${
                        active
                          ? "bg-[#5ea2ff]/12 text-[#f1f4f9] border-[#5ea2ff]/35"
                          : "text-[#9ca6bd] hover:bg-[#171b26] hover:text-[#f1f4f9] border-transparent"
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className={`mm-nav-indicator absolute inset-y-1.5 start-0 w-[3px] rounded-full bg-[#5ea2ff] transition-opacity ${
                          active ? "opacity-100" : "opacity-0"
                        }`}
                      />
                      <span className="flex items-center gap-2.5 min-w-0 ps-1">
                        <Icon
                          className={`h-4 w-4 shrink-0 ${
                            active ? "text-[#5ea2ff]" : "text-[#8a94aa]"
                          }`}
                          aria-hidden="true"
                        />
                        <span className="truncate">{label}</span>
                      </span>
                      {path === "/conflicts" && analytics?.unresolved_conflicts > 0 && (
                        <span className="mm-tabular rounded-full border border-rose-500/35 bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300 leading-none">
                          {analytics.unresolved_conflicts}
                        </span>
                      )}
                    </a>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-[#202534] px-3 py-2.5 text-[11px] text-[#8a94aa] space-y-2">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 min-w-0">
            <span
              className={`h-1.5 w-1.5 rounded-full shrink-0 ${
                health?.status === "ok" ? "bg-emerald-400" : "bg-rose-400"
              }`}
            />
            <span className="truncate text-[#b6c0d4]">
              {health?.status === "ok"
                ? health.llm_enabled
                  ? health.gemini_model
                  : "Rule Engine"
                : "Offline"}
            </span>
          </span>
          <button
            type="button"
            onClick={handleWorkspaceRefresh}
            aria-label="Sync workspace telemetry"
            className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded-[6px] text-[#8a94aa] hover:bg-[#171b26] hover:text-[#f1f4f9]"
          >
            <RefreshCw
              className={`h-3 w-3 ${refreshing ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#090a0f] text-[#f1f4f9] flex">
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      {/* Persistent Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-[232px] lg:shrink-0 lg:flex-col border-e border-[#202534] bg-[#0d0f15] sticky top-0 h-screen">
        <div className="flex items-center gap-2.5 px-3.5 py-3 border-b border-[#202534]">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[8px] border border-[#5ea2ff]/35 bg-[#5ea2ff]/12 text-[#5ea2ff]">
            <MemoryMeshLogo className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="text-[13px] font-semibold tracking-tight text-[#f1f4f9] truncate">
              MemoryMesh
            </div>
            <div className="text-[10px] text-[#8a94aa] truncate">Temporal Knowledge Engine</div>
          </div>
        </div>
        {renderSidebarBody()}
      </aside>

      {/* Mobile Sidebar Overlay */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/75"
            aria-hidden="true"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-50 flex w-64 max-w-[82dvw] flex-col border-e border-[#202534] bg-[#0d0f15]">
            <div className="flex items-center justify-between px-3.5 py-3 border-b border-[#202534]">
              <div className="flex items-center gap-2 text-[#f1f4f9]">
                <MemoryMeshLogo className="h-4 w-4 text-[#5ea2ff]" />
                <span className="text-[13px] font-semibold">MemoryMesh</span>
              </div>
              <button
                ref={mobileCloseBtnRef}
                type="button"
                aria-label="Close navigation menu"
                onClick={() => {
                  setMobileMenuOpen(false);
                  requestAnimationFrame(() => mobileOpenBtnRef.current?.focus());
                }}
                className="min-h-[30px] min-w-[30px] inline-flex items-center justify-center rounded-[7px] text-[#8a94aa] hover:bg-[#171b26] hover:text-white"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            {renderSidebarBody()}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="border-b border-[#202534] bg-[#0d0f15]/90 backdrop-blur sticky top-0 z-20">
          <div className="px-4 sm:px-6 h-12 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                ref={mobileOpenBtnRef}
                type="button"
                aria-label="Open navigation menu"
                onClick={() => setMobileMenuOpen(true)}
                className="lg:hidden min-h-[32px] min-w-[32px] inline-flex items-center justify-center rounded-[8px] border border-[#32394f] bg-[#12151d] text-[#b6c0d4] hover:bg-[#1c212f]"
              >
                <Menu className="h-4 w-4" aria-hidden="true" />
              </button>
              <div className="flex items-baseline gap-2.5 min-w-0">
                <h1 className="text-[14px] sm:text-[15px] font-semibold text-[#f1f4f9] truncate">
                  {meta.title}
                </h1>
                <span className="hidden xl:inline text-xs text-[#8a94aa] truncate">
                  {meta.subtitle}
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2 text-[11px] shrink-0">
              {analytics && (
                <div className="hidden md:flex items-center gap-2.5 rounded-[8px] border border-[#202534] bg-[#0b0d13] px-2.5 py-1 text-[#8a94aa] mm-tabular">
                  <button
                    type="button"
                    onClick={() => navigate("/memories", {})}
                    className="hover:text-[#f1f4f9] transition-colors"
                  >
                    Memories <strong className="text-[#f1f4f9] font-semibold">{analytics.total_memories}</strong>
                  </button>
                  <span className="text-[#2b3246]" aria-hidden="true">|</span>
                  <span>
                    Active <strong className="text-emerald-300 font-semibold">{analytics.active_memories}</strong>
                  </span>
                  <span className="text-[#2b3246]" aria-hidden="true">|</span>
                  <span>
                    Historical <strong className="text-[#b6c0d4] font-semibold">{analytics.historical_memories}</strong>
                  </span>
                  <span className="text-[#2b3246]" aria-hidden="true">|</span>
                  <button
                    type="button"
                    onClick={() => navigate("/conflicts", { status: "UNRESOLVED" })}
                    className="hover:text-rose-200 transition-colors"
                  >
                    Conflicts{" "}
                    <strong
                      className={`font-semibold ${
                        analytics.unresolved_conflicts > 0 ? "text-rose-300" : "text-[#b6c0d4]"
                      }`}
                    >
                      {analytics.unresolved_conflicts}
                    </strong>
                  </button>
                </div>
              )}

              <button
                type="button"
                onClick={() => setPaletteOpen(true)}
                aria-label="Open command palette"
                className="lg:hidden inline-flex items-center gap-1.5 rounded-[8px] border border-[#32394f] bg-[#12151d] px-2.5 py-1 text-[#b6c0d4] hover:text-white min-h-[30px]"
              >
                <Search className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Search</span>
              </button>

              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-medium ${
                  health?.status === "ok"
                    ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                    : "border-rose-500/35 bg-rose-500/10 text-rose-300"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    health?.status === "ok" ? "bg-emerald-400" : "bg-rose-400"
                  }`}
                />
                <span className="hidden sm:inline">
                  {health?.status === "ok"
                    ? health.llm_enabled
                      ? health.gemini_model
                      : "Rule Engine"
                    : "Offline"}
                </span>
                <span className="sm:hidden">
                  {health?.status === "ok" ? "Ready" : "Offline"}
                </span>
              </span>
            </div>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="flex-1 w-full max-w-[1380px] mx-auto px-4 sm:px-6 py-5 focus:outline-none">
          <Suspense fallback={<SkeletonList rows={3} />}>
            {route === "/chat" && <MemoryChatPage />}
            {route === "/input" && <MemoryInputPage />}
            {route === "/memories" && <MemoryExplorerPage />}
            {route === "/conflicts" && <ConflictExplorerPage />}
            {route === "/timeline" && <MemoryTimelinePage />}
            {route === "/graph" && <MemoryGraphPage />}
          </Suspense>
        </main>
      </div>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <WorkspaceProvider>
        <AppShell />
      </WorkspaceProvider>
    </ToastProvider>
  );
}
