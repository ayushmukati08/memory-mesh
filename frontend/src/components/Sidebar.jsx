import React, { useEffect, useRef, useState } from "react";
import {
  Check,
  Menu,
  PanelLeftClose,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";
import { useToast } from "./ToastProvider";
import { ConfirmDialog } from "./ConfirmDialog";
import { ErrorBanner, Kbd, MemoryMeshLogo } from "./UiPrimitives";
import { formatRelativeTime, formatShortTimestamp } from "../utils/formatDate";
import {
  clampSidebarWidth,
  SIDEBAR_COLLAPSED_WIDTH,
  SIDEBAR_DEFAULT_WIDTH,
  SIDEBAR_MAX_WIDTH,
  SIDEBAR_MIN_WIDTH,
} from "../utils/sidebar";
import { closeDialogAnimated } from "../utils/topLayer";

function ConversationHistorySection({
  collapsed = false,
  onSelectDone,
  onRequestDelete,
}) {
  const {
    route,
    navigate,
    chatState,
    loadConversations,
    selectConversation,
    createConversation,
    renameConversation,
  } = useWorkspace();
  const { notify } = useToast();

  const [renamingId, setRenamingId] = useState("");
  const [renameText, setRenameText] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const [creatingConv, setCreatingConv] = useState(false);
  const [actionError, setActionError] = useState("");

  const handleNewChat = async () => {
    if (creatingConv) return;
    setActionError("");
    setCreatingConv(true);
    try {
      const conv = await createConversation();
      if (route !== "/chat") {
        navigate("/chat", { c: conv.id });
      }
      onSelectDone?.();
      notify({ title: "New chat started", tone: "info", durationMs: 2500 });
    } catch (err) {
      setActionError(err.message || "Failed to create conversation.");
    } finally {
      setCreatingConv(false);
    }
  };

  const handleSelectConversation = async (convId) => {
    if (route !== "/chat") {
      navigate("/chat", { c: convId });
    }
    onSelectDone?.();
    await selectConversation(convId);
  };

  const handleRenameSubmit = async (e, convId) => {
    e.preventDefault();
    const trimmed = renameText.trim();
    if (!trimmed || renameBusy) return;
    setActionError("");
    setRenameBusy(true);
    try {
      await renameConversation(convId, trimmed);
      setRenamingId("");
      setRenameText("");
      notify({ title: "Conversation renamed", description: trimmed, tone: "success" });
    } catch (err) {
      setActionError(err.message || "Failed to rename conversation.");
    } finally {
      setRenameBusy(false);
    }
  };

  if (collapsed) {
    return (
      <div className="border-t border-[#E9E7E0] pt-2.5 px-2 flex flex-col items-center gap-1 shrink-0">
        <button
          type="button"
          onClick={handleNewChat}
          disabled={creatingConv}
          title="New Chat"
          aria-label="New Chat"
          className="h-9 w-9 inline-flex items-center justify-center rounded-[8px] border border-[#DCDAD1] bg-[#FFFFFF] text-[#477B70] hover:bg-[#E8F0EC] hover:border-[#C5D9D1] transition-colors disabled:opacity-50"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    );
  }

  return (
    <section
      aria-label="Conversation history"
      className="flex-1 min-h-[140px] flex flex-col border-t border-[#E9E7E0] pt-3 px-3 pb-2 overflow-hidden"
    >
      <div className="flex items-center justify-between gap-2 px-1 pb-2 shrink-0">
        <h2 className="text-[11px] font-semibold uppercase tracking-[0.07em] text-[#68675F]">
          Your Chats
        </h2>
        <span className="mm-tabular rounded-full bg-[#EAE8E1] px-1.5 py-0.5 text-[10px] font-semibold text-[#5C5B55] leading-none">
          {chatState.conversations.length}
        </span>
      </div>

      <button
        type="button"
        onClick={handleNewChat}
        disabled={creatingConv}
        className="shrink-0 w-full mb-2 inline-flex items-center justify-start gap-2 rounded-[8px] border border-[#DCDAD1] bg-[#FFFFFF] px-2.5 py-1.5 text-[12.5px] font-medium text-[#292927] hover:bg-[#FAF9F6] hover:border-[#C6C3B8] transition-colors min-h-[34px] disabled:opacity-50"
      >
        <Plus className="h-3.5 w-3.5 text-[#477B70] shrink-0" aria-hidden="true" />
        <span className="truncate">{creatingConv ? "Starting..." : "New Chat"}</span>
      </button>

      {(chatState.conversationsError || actionError) && (
        <div className="mb-2 shrink-0 space-y-1.5">
          <ErrorBanner message={chatState.conversationsError} onRetry={loadConversations} />
          <ErrorBanner message={actionError} />
        </div>
      )}

      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain space-y-0.5 pe-0.5">
        {chatState.conversationsLoading && !chatState.conversationsLoaded ? (
          <div className="space-y-1.5 py-1" role="status" aria-label="Loading conversations">
            <div className="mm-skeleton h-10 rounded-[8px]" />
            <div className="mm-skeleton h-10 rounded-[8px]" />
            <div className="mm-skeleton h-10 rounded-[8px]" />
          </div>
        ) : chatState.conversations.length === 0 ? (
          <div className="rounded-[8px] border border-dashed border-[#DCDAD1] bg-[#FAF9F6]/70 p-3 text-center text-[11.5px] text-[#68675F] leading-relaxed">
            No saved chats yet. Start a new chat above.
          </div>
        ) : (
          chatState.conversations.map((conv) => {
            const isSelected = conv.id === chatState.activeConversationId;
            const isEditing = renamingId === conv.id;
            const turnsCount = conv.message_count || 0;
            const relTime = formatRelativeTime(conv.updated_at);
            const fullTime = formatShortTimestamp(conv.updated_at);

            return (
              <div
                key={conv.id}
                className={`group rounded-[8px] px-2 py-1.5 transition-colors ${
                  isSelected
                    ? "bg-[#E8F0EC] text-[#292927]"
                    : "hover:bg-[#EAE8E1]/80 text-[#5C5B55]"
                }`}
              >
                {isEditing ? (
                  <form
                    onSubmit={(e) => handleRenameSubmit(e, conv.id)}
                    className="flex items-center gap-1"
                  >
                    <input
                      type="text"
                      aria-label="Rename conversation"
                      autoFocus
                      value={renameText}
                      onChange={(e) => setRenameText(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") {
                          e.stopPropagation();
                          setRenamingId("");
                          setRenameText("");
                        }
                      }}
                      className="flex-1 min-w-0 rounded-[6px] border border-[#DCDAD1] bg-[#FFFFFF] px-2 py-1 text-xs text-[#292927]"
                    />
                    <button
                      type="submit"
                      disabled={renameBusy}
                      aria-label="Save conversation name"
                      className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded text-[#2E6F56] hover:bg-[#FFFFFF]"
                    >
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      aria-label="Cancel rename"
                      onClick={() => {
                        setRenamingId("");
                        setRenameText("");
                      }}
                      className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded text-[#68675F] hover:bg-[#FFFFFF] hover:text-[#292927]"
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </form>
                ) : (
                  <div className="flex items-center justify-between gap-1.5">
                    <button
                      type="button"
                      onClick={() => handleSelectConversation(conv.id)}
                      aria-current={isSelected ? "true" : undefined}
                      className="flex-1 min-w-0 text-left py-0.5"
                    >
                      <div
                        className={`text-[12.5px] truncate ${
                          isSelected ? "font-semibold text-[#292927]" : "font-medium text-[#292927]"
                        }`}
                        title={conv.title}
                      >
                        {conv.title}
                      </div>
                      <div className="mt-0.5 flex items-center gap-1 text-[10.5px] text-[#68675F] mm-tabular truncate">
                        <span>
                          {turnsCount} {turnsCount === 1 ? "turn" : "turns"}
                        </span>
                        {relTime && (
                          <>
                            <span aria-hidden="true">·</span>
                            <span title={fullTime} className="truncate">
                              {relTime}
                            </span>
                          </>
                        )}
                      </div>
                    </button>

                    <div
                      className={`flex items-center gap-0.5 shrink-0 transition-opacity ${
                        isSelected
                          ? "opacity-100"
                          : "opacity-100 lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100 [@media(hover:none)]:opacity-100"
                      }`}
                    >
                      <button
                        type="button"
                        aria-label={`Rename ${conv.title}`}
                        title="Rename"
                        onClick={() => {
                          setRenamingId(conv.id);
                          setRenameText(conv.title);
                        }}
                        className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded-[6px] text-[#68675F] hover:bg-[#FFFFFF] hover:text-[#292927]"
                      >
                        <Pencil className="h-3 w-3" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete ${conv.title}`}
                        title="Delete"
                        onClick={() => onRequestDelete(conv)}
                        className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded-[6px] text-[#68675F] hover:bg-[#FFFFFF] hover:text-[#9F3D36]"
                      >
                        <Trash2 className="h-3 w-3" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}

function SidebarBody({
  navGroups,
  collapsed = false,
  refreshing,
  onOpenPalette,
  onSyncWorkspace,
  onNavSelected,
  onRequestDelete,
}) {
  const { route, navigate, analytics } = useWorkspace();

  const handleNavClick = (e, path) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) {
      return;
    }
    e.preventDefault();
    navigate(path);
    onNavSelected?.();
  };

  return (
    <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
      {/* Quick Search */}
      <div className={collapsed ? "px-2 pt-3 pb-2 shrink-0 flex justify-center" : "px-3 pt-2.5 pb-1.5 shrink-0"}>
        {collapsed ? (
          <button
            type="button"
            onClick={onOpenPalette}
            title="Quick search (Ctrl+K)"
            aria-label="Quick search"
            className="h-9 w-9 inline-flex items-center justify-center rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] text-[#68675F] hover:border-[#DCDAD1] hover:text-[#292927] transition-colors"
          >
            <Search className="h-4 w-4" aria-hidden="true" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onOpenPalette}
            className="w-full flex items-center justify-between gap-2 rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#68675F] hover:border-[#DCDAD1] hover:text-[#292927] transition-colors min-h-[34px]"
          >
            <span className="flex items-center gap-2 min-w-0">
              <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">Quick search…</span>
            </span>
            <Kbd>Ctrl K</Kbd>
          </button>
        )}
      </div>

      {/* Primary Navigation + Integrated Conversation History */}
      <div className="flex-1 min-h-0 flex flex-col overflow-y-auto overscroll-contain">
        <nav
          aria-label="Primary"
          className={collapsed ? "px-2 py-2 space-y-3 shrink-0" : "px-3 py-2 space-y-3 shrink-0"}
        >
          {navGroups.map((sec) => (
            <div key={sec.group}>
              {!collapsed && (
                <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#68675F]">
                  {sec.group}
                </div>
              )}
              <ul className={collapsed ? "space-y-1 flex flex-col items-center" : "space-y-0.5"}>
                {sec.items.map(({ path, label, icon: Icon }) => {
                  const active = route === path;
                  const conflictCount =
                    path === "/conflicts" ? analytics?.unresolved_conflicts || 0 : 0;

                  if (collapsed) {
                    return (
                      <li key={path}>
                        <a
                          href={path}
                          aria-current={active ? "page" : undefined}
                          aria-label={label}
                          title={label}
                          onClick={(e) => handleNavClick(e, path)}
                          className={`mm-nav-link relative h-9 w-9 flex items-center justify-center rounded-[8px] transition-colors ${
                            active
                              ? "bg-[#E8F0EC] text-[#292927]"
                              : "text-[#5C5B55] hover:bg-[#EAE8E1]/80 hover:text-[#292927]"
                          }`}
                        >
                          <Icon
                            className={`h-4 w-4 shrink-0 ${
                              active ? "text-[#477B70]" : "text-[#68675F]"
                            }`}
                            aria-hidden="true"
                          />
                          {conflictCount > 0 && (
                            <span
                              className="absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-[#9F3D36]"
                              aria-label={`${conflictCount} unresolved conflicts`}
                            />
                          )}
                        </a>
                      </li>
                    );
                  }

                  return (
                    <li key={path}>
                      <a
                        href={path}
                        aria-current={active ? "page" : undefined}
                        onClick={(e) => handleNavClick(e, path)}
                        className={`mm-nav-link relative flex items-center justify-between gap-2 rounded-[8px] px-2.5 py-1.5 text-[13px] font-medium transition-colors min-h-[34px] ${
                          active
                            ? "bg-[#E8F0EC] text-[#292927]"
                            : "text-[#5C5B55] hover:bg-[#EAE8E1]/75 hover:text-[#292927]"
                        }`}
                      >
                        <span className="flex items-center gap-2.5 min-w-0">
                          <Icon
                            className={`h-4 w-4 shrink-0 ${
                              active ? "text-[#477B70]" : "text-[#68675F]"
                            }`}
                            aria-hidden="true"
                          />
                          <span className="truncate">{label}</span>
                        </span>
                        {conflictCount > 0 && (
                          <span className="mm-tabular rounded-full border border-[#EAC4C1] bg-[#FCEEEE] px-1.5 py-0.5 text-[10px] font-semibold text-[#9F3D36] leading-none">
                            {conflictCount}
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

        <ConversationHistorySection
          collapsed={collapsed}
          onSelectDone={onNavSelected}
          onRequestDelete={onRequestDelete}
        />
      </div>

      {/* Sync Workspace Footer */}
      <div
        className={`shrink-0 border-t border-[#E9E7E0] text-[11px] text-[#68675F] ${
          collapsed ? "p-2 flex justify-center" : "px-3 py-2"
        }`}
      >
        {collapsed ? (
          <button
            type="button"
            onClick={onSyncWorkspace}
            aria-label="Sync workspace telemetry"
            title="Sync workspace"
            className="h-9 w-9 inline-flex items-center justify-center rounded-[8px] text-[#68675F] hover:bg-[#EAE8E1]/80 hover:text-[#292927] transition-colors"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
          </button>
        ) : (
          <button
            type="button"
            onClick={onSyncWorkspace}
            aria-label="Sync workspace telemetry"
            className="w-full min-h-[32px] inline-flex items-center justify-between gap-2 rounded-[7px] px-2 py-1 text-[#68675F] hover:bg-[#EAE8E1]/75 hover:text-[#292927] transition-colors"
          >
            <span>Sync workspace</span>
            <RefreshCw
              className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
          </button>
        )}
      </div>
    </div>
  );
}

export function DesktopSidebar({
  navGroups,
  width,
  collapsed,
  onToggleCollapse,
  onWidthChange,
  onResetWidth,
  refreshing,
  onOpenPalette,
  onSyncWorkspace,
  onRequestDelete,
}) {
  const [isResizing, setIsResizing] = useState(false);
  const dragStartRef = useRef({ x: 0, width: SIDEBAR_DEFAULT_WIDTH });

  useEffect(() => {
    if (!isResizing) return undefined;
    document.body.classList.add("mm-resizing-sidebar");

    const onPointerMove = (e) => {
      const delta = e.clientX - dragStartRef.current.x;
      onWidthChange(clampSidebarWidth(dragStartRef.current.width + delta));
    };

    const onPointerUp = () => {
      setIsResizing(false);
    };

    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    window.addEventListener("pointercancel", onPointerUp);
    return () => {
      document.body.classList.remove("mm-resizing-sidebar");
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("pointercancel", onPointerUp);
    };
  }, [isResizing, onWidthChange]);

  const handleResizePointerDown = (e) => {
    if (collapsed) return;
    e.preventDefault();
    dragStartRef.current = { x: e.clientX, width };
    setIsResizing(true);
  };

  const handleResizeKeyDown = (e) => {
    if (collapsed) return;
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      onWidthChange(Math.max(SIDEBAR_MIN_WIDTH, width - 16));
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      onWidthChange(Math.min(SIDEBAR_MAX_WIDTH, width + 16));
    } else if (e.key === "Home") {
      e.preventDefault();
      onWidthChange(SIDEBAR_MIN_WIDTH);
    } else if (e.key === "End") {
      e.preventDefault();
      onWidthChange(SIDEBAR_MAX_WIDTH);
    }
  };

  const appliedWidth = collapsed ? SIDEBAR_COLLAPSED_WIDTH : width;

  return (
    <aside
      aria-label="Sidebar navigation and chat history"
      style={{ width: `${appliedWidth}px` }}
      className={`hidden lg:flex lg:shrink-0 lg:flex-col relative border-e border-[#E9E7E0] bg-[#F3F2EE] sticky top-0 mm-sidebar-shell overflow-hidden ${
        isResizing ? "" : "transition-[width] duration-150 ease-out"
      }`}
    >
      {/* Sidebar Header */}
      <div
        className={`shrink-0 flex items-center border-b border-[#E9E7E0] h-12 ${
          collapsed ? "justify-center px-2" : "justify-between gap-2 px-3"
        }`}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] text-[#477B70]">
            <MemoryMeshLogo className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="text-[13px] font-semibold tracking-tight text-[#292927] truncate">
                MemoryMesh
              </div>
              <div className="text-[10px] text-[#68675F] truncate leading-tight">
                Temporal Knowledge Engine
              </div>
            </div>
          )}
        </div>

        {!collapsed && (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            title="Collapse sidebar"
            className="h-7 w-7 shrink-0 inline-flex items-center justify-center rounded-[7px] text-[#68675F] hover:bg-[#EAE8E1] hover:text-[#292927] transition-colors"
          >
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      <SidebarBody
        navGroups={navGroups}
        collapsed={collapsed}
        refreshing={refreshing}
        onOpenPalette={onOpenPalette}
        onSyncWorkspace={onSyncWorkspace}
        onRequestDelete={onRequestDelete}
      />

      {/* Vertical Resize Handle on Right Edge */}
      {!collapsed && (
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize sidebar"
          aria-valuemin={SIDEBAR_MIN_WIDTH}
          aria-valuemax={SIDEBAR_MAX_WIDTH}
          aria-valuenow={width}
          tabIndex={0}
          title="Drag to resize sidebar (double-click to reset)"
          onPointerDown={handleResizePointerDown}
          onKeyDown={handleResizeKeyDown}
          onDoubleClick={onResetWidth}
          style={{ touchAction: "none" }}
          className="group absolute top-0 bottom-0 right-0 w-2 cursor-col-resize z-20 flex justify-end focus:outline-none"
        >
          <span
            className={`h-full w-[2px] transition-colors ${
              isResizing
                ? "bg-[#477B70]"
                : "bg-transparent group-hover:bg-[#477B70]/50 group-focus-visible:bg-[#477B70]"
            }`}
          />
        </div>
      )}
    </aside>
  );
}

export function MobileNavDrawer({
  id,
  open,
  onClose,
  navGroups,
  refreshing,
  onOpenPalette,
  onSyncWorkspace,
  onRequestDelete,
}) {
  const dialogRef = useRef(null);
  const sheetRef = useRef(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      if (!dlg.open) {
        dlg.removeAttribute("data-closing");
        dlg.showModal();
      }
    } else if (dlg.open) {
      closeDialogAnimated(dlg);
    }
  }, [open]);

  const handleBackdropClick = (e) => {
    if (sheetRef.current && !sheetRef.current.contains(e.target)) {
      onClose();
    }
  };

  return (
    <dialog
      ref={dialogRef}
      id={id}
      aria-label="Navigation and conversation history drawer"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClose={() => {
        if (open) onClose();
      }}
      onClick={handleBackdropClick}
      className="mm-drawer-dialog lg:hidden"
    >
      <aside
        ref={sheetRef}
        className="mm-drawer-sheet flex w-[min(300px,84dvw)] flex-col border-e border-[#E9E7E0] bg-[#F3F2EE] shadow-[0_16px_40px_rgb(41_41_39_/_0.18)]"
      >
        <div className="shrink-0 flex items-center justify-between px-3.5 h-12 border-b border-[#E9E7E0]">
          <div className="flex items-center gap-2 text-[#292927]">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[8px] border border-[#E9E7E0] bg-[#FFFFFF] text-[#477B70]">
              <MemoryMeshLogo className="h-4 w-4" />
            </div>
            <span className="text-[13px] font-semibold">MemoryMesh</span>
          </div>
          <button
            type="button"
            autoFocus
            aria-label="Close navigation menu"
            onClick={onClose}
            className="min-h-[34px] min-w-[34px] inline-flex items-center justify-center rounded-[7px] text-[#68675F] hover:bg-[#EAE8E1] hover:text-[#292927]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <SidebarBody
          navGroups={navGroups}
          collapsed={false}
          refreshing={refreshing}
          onOpenPalette={() => {
            onClose();
            onOpenPalette();
          }}
          onSyncWorkspace={onSyncWorkspace}
          onNavSelected={onClose}
          onRequestDelete={onRequestDelete}
        />
      </aside>
    </dialog>
  );
}

export function ConversationDeleteModal({ target, busy, onCancel, onConfirm }) {
  return (
    <ConfirmDialog
      open={Boolean(target)}
      title="Delete Conversation?"
      message={
        target
          ? `Delete "${target.title}" and its saved Q&A history? Your stored knowledge memories and sources will not be affected.`
          : ""
      }
      confirmLabel="Delete Conversation"
      destructive
      busy={busy}
      onCancel={onCancel}
      onConfirm={onConfirm}
    />
  );
}
