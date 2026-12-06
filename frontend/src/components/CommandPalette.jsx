import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Command,
  Database,
  MessageSquare,
  Network,
  Plus,
  PlusCircle,
  RefreshCw,
  Search,
  Sparkles,
} from "lucide-react";
import { api } from "../services/api";
import { useWorkspace } from "../context/WorkspaceContext";
import { useToast } from "./ToastProvider";
import { closeDialogAnimated } from "../utils/topLayer";
import { Kbd } from "./UiPrimitives";

const PAGE_COMMANDS = [
  {
    id: "nav-chat",
    group: "Navigation",
    label: "Go to Memory Chat",
    subtitle: "Ask grounded questions & review citations",
    keywords: "chat ask qa conversation",
    icon: MessageSquare,
    path: "/chat",
  },
  {
    id: "nav-input",
    group: "Navigation",
    label: "Go to Add Memory",
    subtitle: "Ingest notes, facts, or text files",
    keywords: "add input ingest upload document",
    icon: PlusCircle,
    path: "/input",
  },
  {
    id: "nav-memories",
    group: "Navigation",
    label: "Go to Memory Explorer",
    subtitle: "Browse, filter & inspect stored facts",
    keywords: "memories explorer table provenance",
    icon: Database,
    path: "/memories",
  },
  {
    id: "nav-conflicts",
    group: "Navigation",
    label: "Go to Conflict Resolution",
    subtitle: "Compare contradictions & supersede claims",
    keywords: "conflicts contradictions resolve",
    icon: AlertTriangle,
    path: "/conflicts",
  },
  {
    id: "nav-timeline",
    group: "Navigation",
    label: "Go to Timeline",
    subtitle: "Track attribute evolution across dates",
    keywords: "timeline history temporal evolution",
    icon: Clock,
    path: "/timeline",
  },
  {
    id: "nav-graph",
    group: "Navigation",
    label: "Go to Knowledge Graph",
    subtitle: "Explore entities, sources & conflict topology",
    keywords: "graph topology network nodes edges",
    icon: Network,
    path: "/graph",
  },
];

/**
 * Raycast-style native <dialog> Command Palette (Ctrl+K / Cmd+K).
 */
export function CommandPalette({ open, onClose }) {
  const {
    navigate,
    refreshKey,
    refreshStats,
    chatState,
    explorerState,
    timelineState,
    graphState,
    createConversation,
    selectConversation,
  } = useWorkspace();
  const { notify } = useToast();

  const dialogRef = useRef(null);
  const inputRef = useRef(null);
  const fetchedRefreshRef = useRef(-1);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [fallbackEntities, setFallbackEntities] = useState([]);

  const knownEntities = useMemo(() => {
    const candidates =
      explorerState.entities?.length > 0
        ? explorerState.entities
        : timelineState.entities?.length > 0
        ? timelineState.entities
        : graphState.entities?.length > 0
        ? graphState.entities
        : fallbackEntities;
    return candidates || [];
  }, [explorerState.entities, timelineState.entities, graphState.entities, fallbackEntities]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      setQuery("");
      setActiveIndex(0);
      if (!dlg.open) {
        dlg.removeAttribute("data-closing");
        dlg.showModal();
      }
      requestAnimationFrame(() => inputRef.current?.focus());
      if (fetchedRefreshRef.current !== refreshKey) {
        fetchedRefreshRef.current = refreshKey;
        api
          .listEntities()
          .then((res) => setFallbackEntities(res.entities || []))
          .catch(() => {});
      }
    } else if (dlg.open) {
      closeDialogAnimated(dlg);
    }
  }, [open, refreshKey]);

  const allItems = useMemo(() => {
    const items = [];

    for (const p of PAGE_COMMANDS) {
      items.push({
        ...p,
        run: () => navigate(p.path),
      });
    }

    items.push({
      id: "act-new-chat",
      group: "Actions",
      label: "New Chat Conversation",
      subtitle: "Create a fresh persistent Q&A thread",
      keywords: "new chat conversation create thread",
      icon: Plus,
      run: async () => {
        try {
          const conv = await createConversation();
          navigate("/chat", { c: conv.id });
          notify({ title: "New conversation created", tone: "success" });
        } catch (err) {
          notify({
            title: "Could not create conversation",
            description: err?.message || "Backend request failed.",
            tone: "error",
          });
        }
      },
    });

    items.push({
      id: "act-unresolved",
      group: "Actions",
      label: "Review Unresolved Conflicts",
      subtitle: "Jump directly to unresolved disputes",
      keywords: "unresolved conflicts inspect filter",
      icon: Sparkles,
      run: () => navigate("/conflicts", { status: "UNRESOLVED" }),
    });

    items.push({
      id: "act-refresh",
      group: "Actions",
      label: "Refresh Workspace Data",
      subtitle: "Reload active counts, health & page queries",
      keywords: "refresh reload sync health stats",
      icon: RefreshCw,
      run: () => {
        refreshStats();
        notify({ title: "Workspace refreshed", tone: "info" });
      },
    });

    for (const conv of chatState.conversations || []) {
      items.push({
        id: `conv-${conv.id}`,
        group: "Conversations",
        label: conv.title || "Untitled conversation",
        subtitle: `${conv.message_count || 0} turns · Memory Chat thread`,
        keywords: `conversation chat ${conv.title || ""}`,
        icon: MessageSquare,
        run: () => {
          navigate("/chat", { c: conv.id });
          selectConversation(conv.id);
        },
      });
    }

    for (const ent of knownEntities) {
      items.push({
        id: `ent-mem-${ent.id}`,
        group: "Entities",
        label: `Explore: ${ent.canonical_name}`,
        subtitle: `Filter memories for ${ent.entity_type || "entity"}`,
        keywords: `entity memory explore ${ent.canonical_name} ${ent.entity_type || ""}`,
        icon: Database,
        run: () => navigate("/memories", { entity: ent.canonical_name }),
      });
      items.push({
        id: `ent-tl-${ent.id}`,
        group: "Entities",
        label: `Timeline: ${ent.canonical_name}`,
        subtitle: `Inspect temporal evolution`,
        keywords: `entity timeline history ${ent.canonical_name}`,
        icon: Clock,
        run: () => navigate("/timeline", { entity: ent.id }),
      });
      items.push({
        id: `ent-graph-${ent.id}`,
        group: "Entities",
        label: `Graph Scope: ${ent.canonical_name}`,
        subtitle: `Focus knowledge graph neighborhood`,
        keywords: `entity graph network ${ent.canonical_name}`,
        icon: Network,
        run: () => navigate("/graph", { entity: ent.id }),
      });
    }

    return items;
  }, [
    chatState.conversations,
    knownEntities,
    navigate,
    createConversation,
    selectConversation,
    refreshStats,
    notify,
  ]);

  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) {
      // Keep default palette clean: Navigation + Actions + first few conversations
      return allItems.filter(
        (item) =>
          item.group === "Navigation" ||
          item.group === "Actions" ||
          item.group === "Conversations"
      ).slice(0, 14);
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    return allItems
      .filter((item) => {
        const hay = `${item.label} ${item.subtitle} ${item.keywords} ${item.group}`.toLowerCase();
        return tokens.every((tok) => hay.includes(tok));
      })
      .slice(0, 20);
  }, [allItems, query]);

  useEffect(() => {
    if (activeIndex >= filteredItems.length) {
      setActiveIndex(0);
    }
  }, [filteredItems.length, activeIndex]);

  const executeItem = (item) => {
    if (!item) return;
    if (dialogRef.current?.open) {
      dialogRef.current.close();
      dialogRef.current.returnValue = "";
    }
    onClose();
    item.run();
  };

  const handleKeyDown = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (filteredItems.length > 0) {
        setActiveIndex((prev) => (prev + 1) % filteredItems.length);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (filteredItems.length > 0) {
        setActiveIndex((prev) => (prev - 1 + filteredItems.length) % filteredItems.length);
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      executeItem(filteredItems[activeIndex]);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      closedby="any"
      aria-labelledby="command-palette-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClose={() => {
        if (dialogRef.current) {
          dialogRef.current.returnValue = "";
        }
        onClose();
      }}
      className="mm-dialog mx-auto mt-[10dvh] mb-auto w-[min(94dvw,600px)] rounded-[14px] border border-[#32394f] bg-[#12151d] p-0 text-[#f1f4f9] shadow-[0_24px_60px_rgb(0_0_0_/_0.78)]"
    >
      {open && (
        <div className="flex flex-col max-h-[72dvh]" onKeyDown={handleKeyDown}>
          <h1 id="command-palette-title" className="visually-hidden">
            MemoryMesh Command Palette
          </h1>

          <div className="flex items-center gap-2.5 border-b border-[#202534] bg-[#0d0f15] px-4 py-3">
            <Search className="h-4 w-4 shrink-0 text-[#8a94aa]" aria-hidden="true" />
            <input
              ref={inputRef}
              type="search"
              aria-label="Search views, actions, conversations, and entities"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActiveIndex(0);
              }}
              placeholder="Jump to view, conversation, entity, or action..."
              className="flex-1 min-w-0 bg-transparent text-sm text-[#f1f4f9] placeholder:text-[#8a94aa] focus:outline-none"
            />
            <Kbd>Esc</Kbd>
          </div>

          <div className="overflow-y-auto p-2 space-y-1">
            {filteredItems.length === 0 ? (
              <div className="px-4 py-8 text-center text-xs text-[#8a94aa]">
                No matching views, conversations, or entities for &ldquo;{query}&rdquo;.
              </div>
            ) : (
              <ul role="listbox" aria-label="Command palette results" className="space-y-0.5">
                {filteredItems.map((item, idx) => {
                  const Icon = item.icon;
                  const selected = idx === activeIndex;
                  return (
                    <li key={item.id} role="option" aria-selected={selected}>
                      <button
                        type="button"
                        onMouseEnter={() => setActiveIndex(idx)}
                        onClick={() => executeItem(item)}
                        className={`w-full flex items-center justify-between gap-3 rounded-[9px] px-3 py-2 text-left transition-colors ${
                          selected
                            ? "bg-[#5ea2ff]/14 text-[#f1f4f9] border border-[#5ea2ff]/35"
                            : "text-[#b6c0d4] border border-transparent hover:bg-[#1c212f]"
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-[7px] border ${
                              selected
                                ? "border-[#5ea2ff]/40 bg-[#5ea2ff]/15 text-[#5ea2ff]"
                                : "border-[#252b3b] bg-[#161a24] text-[#8a94aa]"
                            }`}
                          >
                            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                          </span>
                          <div className="min-w-0">
                            <div className="text-[13px] font-medium text-[#f1f4f9] truncate">
                              {item.label}
                            </div>
                            <div className="text-[11px] text-[#8a94aa] truncate">
                              {item.subtitle}
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          <span className="rounded px-1.5 py-0.5 text-[10px] font-medium text-[#8a94aa] bg-[#0b0d13] border border-[#202534]">
                            {item.group}
                          </span>
                          {selected && <ArrowRight className="h-3.5 w-3.5 text-[#5ea2ff]" aria-hidden="true" />}
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#202534] bg-[#0d0f15] px-4 py-2 text-[11px] text-[#8a94aa]">
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center gap-1">
                <Kbd>↑</Kbd>
                <Kbd>↓</Kbd> navigate
              </span>
              <span className="inline-flex items-center gap-1">
                <Kbd>↵</Kbd> run
              </span>
            </div>
            <span className="inline-flex items-center gap-1">
              <Command className="h-3 w-3" aria-hidden="true" /> MemoryMesh Command Palette
            </span>
          </div>
        </div>
      )}
    </dialog>
  );
}
