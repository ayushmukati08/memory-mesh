import React, { Suspense, lazy, useEffect, useState } from "react";
import {
  AlertTriangle,
  Clock,
  Database,
  Menu,
  MessageSquare,
  Network,
  PanelLeftOpen,
  PlusCircle,
  Search,
} from "lucide-react";
import { WorkspaceProvider, useWorkspace } from "./context/WorkspaceContext";
import { ToastProvider, useToast } from "./components/ToastProvider";
import { CommandPalette } from "./components/CommandPalette";
import {
  ConversationDeleteModal,
  DesktopSidebar,
  MobileNavDrawer,
} from "./components/Sidebar";
import {
  readStoredSidebarCollapsed,
  readStoredSidebarWidth,
  SIDEBAR_COLLAPSED_STORAGE_KEY,
  SIDEBAR_DEFAULT_WIDTH,
  SIDEBAR_WIDTH_STORAGE_KEY,
} from "./utils/sidebar";
import { SkeletonList } from "./components/UiPrimitives";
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
  const {
    route,
    navigate,
    analytics,
    health,
    refreshStats,
    chatState,
    loadConversations,
    deleteConversation,
  } = useWorkspace();
  const { notify } = useToast();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(() => readStoredSidebarWidth());
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => readStoredSidebarCollapsed());
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  const meta = ROUTE_META[route] || { title: "MemoryMesh", subtitle: "Temporal AI Memory" };
  const isChatRoute = route === "/chat";

  // Ensure sidebar conversation history is loaded regardless of initial route
  useEffect(() => {
    if (!chatState.conversationsLoaded && !chatState.conversationsLoading) {
      loadConversations();
    }
  }, [chatState.conversationsLoaded, chatState.conversationsLoading, loadConversations]);

  // Persist sidebar preferences cleanly without page reload
  useEffect(() => {
    try {
      window.localStorage.setItem(SIDEBAR_WIDTH_STORAGE_KEY, String(sidebarWidth));
    } catch {
      // Ignore storage errors
    }
  }, [sidebarWidth]);

  useEffect(() => {
    try {
      window.localStorage.setItem(SIDEBAR_COLLAPSED_STORAGE_KEY, String(sidebarCollapsed));
    } catch {
      // Ignore storage errors
    }
  }, [sidebarCollapsed]);

  // Automatically close mobile drawer if viewport expands to desktop breakpoint
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const onChange = (e) => {
      if (e.matches) {
        setMobileMenuOpen(false);
      }
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  // Dynamic SPA document title (WCAG 2.4.2 Page Titled)
  useEffect(() => {
    document.title = `${meta.title} | MemoryMesh`;
  }, [meta.title]);

  // Global Ctrl+K / Cmd+K shortcut for Command Palette
  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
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

  const handleWorkspaceRefresh = () => {
    setRefreshing(true);
    refreshStats();
    notify({ title: "Workspace telemetry synced", tone: "info", durationMs: 2600 });
    setTimeout(() => setRefreshing(false), 450);
  };

  const handleConfirmDeleteConversation = async () => {
    if (!deleteTarget || deleteBusy) return;
    setDeleteBusy(true);
    const removedTitle = deleteTarget.title;
    try {
      await deleteConversation(deleteTarget.id);
      setDeleteTarget(null);
      notify({
        title: "Conversation deleted",
        description: removedTitle,
        tone: "info",
      });
    } catch (err) {
      notify({
        title: "Delete failed",
        description: err.message || "Could not delete conversation.",
        tone: "danger",
      });
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <div
      className={`bg-[#FAF9F6] text-[#292927] flex ${
        isChatRoute ? "mm-app-locked" : "mm-app-scroll"
      }`}
    >
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      {/* Unified Desktop Resizable & Collapsible Sidebar */}
      <DesktopSidebar
        navGroups={NAV_GROUPS}
        width={sidebarWidth}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        onWidthChange={setSidebarWidth}
        onResetWidth={() => setSidebarWidth(SIDEBAR_DEFAULT_WIDTH)}
        refreshing={refreshing}
        onOpenPalette={() => setPaletteOpen(true)}
        onSyncWorkspace={handleWorkspaceRefresh}
        onRequestDelete={setDeleteTarget}
      />

      {/* Mobile Top-Layer Navigation & History Drawer */}
      <MobileNavDrawer
        id="mobile-nav-drawer"
        open={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
        navGroups={NAV_GROUPS}
        refreshing={refreshing}
        onOpenPalette={() => setPaletteOpen(true)}
        onSyncWorkspace={handleWorkspaceRefresh}
        onRequestDelete={setDeleteTarget}
      />

      {/* Main Column */}
      <div className="flex-1 min-w-0 min-h-0 flex flex-col">
        <header className="mm-app-header shrink-0 border-b border-[#EFECE6] bg-[#FAF9F6]/90 backdrop-blur sticky top-0 z-20">
          <div className="px-4 sm:px-6 h-12 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                type="button"
                aria-label="Open navigation menu"
                aria-expanded={mobileMenuOpen}
                aria-controls="mobile-nav-drawer"
                onClick={() => setMobileMenuOpen(true)}
                className="lg:hidden min-h-[34px] min-w-[34px] inline-flex items-center justify-center rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] text-[#5C5B55] hover:bg-[#F3F2EE]"
              >
                <Menu className="h-4 w-4" aria-hidden="true" />
              </button>

              {sidebarCollapsed && (
                <button
                  type="button"
                  aria-label="Expand sidebar"
                  title="Expand sidebar"
                  onClick={() => setSidebarCollapsed(false)}
                  className="hidden lg:inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] text-[#5C5B55] hover:bg-[#F3F2EE] hover:text-[#292927] transition-colors"
                >
                  <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
                </button>
              )}

              <div className="flex items-baseline gap-2.5 min-w-0">
                <h1 className="text-[14px] sm:text-[15px] font-semibold text-[#292927] truncate">
                  {meta.title}
                </h1>
                <span className="hidden xl:inline text-xs text-[#68675F] truncate">
                  {meta.subtitle}
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2.5 sm:gap-3 text-[11px] shrink-0">
              {analytics && (
                <div className="mm-header-telemetry items-center gap-2.5 text-[#68675F] mm-tabular">
                  <button
                    type="button"
                    onClick={() => navigate("/memories", {})}
                    className="hover:text-[#292927] transition-colors"
                  >
                    Memories <strong className="text-[#292927] font-semibold">{analytics.total_memories}</strong>
                  </button>
                  <span className="text-[#C6C3B8]" aria-hidden="true">·</span>
                  <span>
                    Active <strong className="text-[#2E6F56] font-semibold">{analytics.active_memories}</strong>
                  </span>
                  <span className="text-[#C6C3B8]" aria-hidden="true">·</span>
                  <span>
                    Historical <strong className="text-[#5C5B55] font-semibold">{analytics.historical_memories}</strong>
                  </span>
                  <span className="text-[#C6C3B8]" aria-hidden="true">·</span>
                  <button
                    type="button"
                    onClick={() => navigate("/conflicts", { status: "UNRESOLVED" })}
                    className="hover:text-[#292927] transition-colors"
                  >
                    Conflicts{" "}
                    <strong
                      className={`font-semibold ${
                        analytics.unresolved_conflicts > 0 ? "text-[#9F3D36]" : "text-[#5C5B55]"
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
                className="lg:hidden inline-flex items-center gap-1.5 rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1 text-[#5C5B55] hover:text-[#292927] min-h-[32px]"
              >
                <Search className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Search</span>
              </button>

              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-medium ${
                  health?.status === "ok"
                    ? "border-[#C7DFD3] bg-[#EAF3EE] text-[#2E6F56]"
                    : "border-[#EAC4C1] bg-[#FCEEEE] text-[#9F3D36]"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    health?.status === "ok" ? "bg-[#2E6F56]" : "bg-[#9F3D36]"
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

        <main
          id="main-content"
          tabIndex={-1}
          className={
            isChatRoute
              ? "flex-1 min-h-0 w-full flex flex-col overflow-hidden focus:outline-none"
              : "flex-1 w-full max-w-[1380px] mx-auto px-4 sm:px-6 py-5 focus:outline-none"
          }
        >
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

      <ConversationDeleteModal
        target={deleteTarget}
        busy={deleteBusy}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDeleteConversation}
      />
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
