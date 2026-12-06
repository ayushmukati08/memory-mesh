import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  MessageSquare,
  Pencil,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  User,
  X,
} from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/ToastProvider";
import {
  Button,
  EmptyState,
  ErrorBanner,
  Kbd,
  SkeletonList,
} from "../components/UiPrimitives";

const STARTER_PROMPTS = [
  "Which programming language does Project Atlas use?",
  "Who was the original lead of Project Atlas?",
  "What happened to Project Atlas's database?",
];

function formatTimestamp(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

function ChatTurnCard({ item, defaultExpanded = true }) {
  const [showEvidence, setShowEvidence] = useState(defaultExpanded);
  const resp = item.response || {};
  const memories = resp.memories_used || [];
  const sources = resp.sources || [];
  const confidence = Number(resp.confidence ?? item.confidence ?? 0);

  return (
    <article className="rounded-[12px] border border-[#202534] bg-[#12151d] overflow-hidden">
      {/* User Question Header */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#202534] bg-[#0f1219] px-5 py-3.5">
        <div className="flex items-start gap-2.5 min-w-0">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[#32394f] bg-[#171b26] text-[#8a94aa]">
            <User className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <div className="text-[14px] font-medium text-[#f1f4f9] leading-snug">
              {item.question}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#8a94aa] shrink-0 mm-tabular">
          {item.created_at && <span>{formatTimestamp(item.created_at)}</span>}
          {resp.query_intent?.intent && (
            <span className="rounded-full border border-[#2c3347] bg-[#161a24] px-2 py-0.5 mm-mono text-[10px] text-[#b6c0d4]">
              intent: {resp.query_intent.intent}
            </span>
          )}
          <span className="rounded-full border border-[#2c3347] bg-[#161a24] px-2 py-0.5 text-[#b6c0d4]">
            Confidence{" "}
            <strong className="text-[#f1f4f9] mm-mono font-semibold">
              {confidence.toFixed(2)}
            </strong>
          </span>
        </div>
      </div>

      {/* Answer Body */}
      <div className="px-5 py-4 space-y-4">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[#5ea2ff]/35 bg-[#5ea2ff]/12 text-[#5ea2ff]">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          </span>
          <p className="flex-1 text-[15px] text-[#f1f4f9] leading-[1.65] whitespace-pre-wrap">
            {resp.answer || item.answer}
          </p>
        </div>

        {resp.uncertainty_warnings?.length > 0 && (
          <div className="rounded-[9px] border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200 flex items-start gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" aria-hidden="true" />
            <ul className="space-y-0.5">
              {resp.uncertainty_warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Quiet Provenance Disclosure Toggle */}
        <div className="pt-1 border-t border-[#1d2230]">
          <button
            type="button"
            aria-expanded={showEvidence}
            onClick={() => setShowEvidence((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-[6px] px-1.5 py-1 text-[11px] font-medium text-[#8a94aa] hover:bg-[#171b26] hover:text-[#f1f4f9] transition-colors min-h-[26px]"
          >
            {showEvidence ? (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>
              Evidence &amp; Sources ({memories.length} memories · {sources.length} sources)
            </span>
          </button>

          {showEvidence && (
            <div className="mt-2.5 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div className="rounded-[9px] border border-[#202534] bg-[#0b0d13] p-3.5 space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8a94aa] flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                  Supporting Memories ({memories.length})
                </div>
                {memories.length ? (
                  <ul className="space-y-2">
                    {memories.map((m) => (
                      <li
                        key={m.id}
                        className="border-b border-[#1c212f] pb-2 last:border-0 last:pb-0 space-y-1"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-medium text-[#f1f4f9] leading-snug">
                            {m.entity_name || m.entity_id}:{" "}
                            <span className="mm-mono text-[11px] text-[#5ea2ff]">{m.attribute}</span> ={" "}
                            <span className="text-emerald-300">{m.value}</span>
                          </span>
                          <StatusBadge value={m.status} />
                        </div>
                        <div className="text-[11px] text-[#8a94aa] mm-mono">
                          context: {m.context} · valid: {m.valid_from || "?"} →{" "}
                          {m.valid_to || "Present"}
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[#8a94aa]">None</p>
                )}
              </div>

              <div className="rounded-[9px] border border-[#202534] bg-[#0b0d13] p-3.5 space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8a94aa] flex items-center gap-1.5">
                  <FileText className="h-3.5 w-3.5 text-[#5ea2ff]" aria-hidden="true" />
                  Source References ({sources.length})
                </div>
                {sources.length ? (
                  <ul className="space-y-2">
                    {sources.map((s) => (
                      <li
                        key={s.source_id || s.id}
                        className="border-b border-[#1c212f] pb-2 last:border-0 last:pb-0 space-y-1"
                      >
                        <div className="font-medium text-[#f1f4f9]">
                          {s.source_name}{" "}
                          <span className="mm-mono text-[10px] text-[#8a94aa]">
                            ({s.source_type})
                          </span>
                        </div>
                        <blockquote className="text-[11px] text-[#b6c0d4] italic leading-relaxed border-s-2 border-[#32394f] ps-2.5">
                          &ldquo;{s.original_content}&rdquo;
                        </blockquote>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[#8a94aa]">No source citations</p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </article>
  );
}

export function MemoryChatPage() {
  const {
    chatState,
    setChatState,
    loadConversations,
    loadConversationMessages,
    selectConversation,
    createConversation,
    renameConversation,
    deleteConversation,
    sendMessage,
  } = useWorkspace();
  const { notify } = useToast();

  const [renamingId, setRenamingId] = useState("");
  const [renameText, setRenameText] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [creatingConv, setCreatingConv] = useState(false);
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    if (!chatState.conversationsLoaded && !chatState.conversationsLoading) {
      loadConversations();
    }
  }, [chatState.conversationsLoaded, chatState.conversationsLoading, loadConversations]);

  useEffect(() => {
    if (
      chatState.conversationsLoaded &&
      chatState.activeConversationId &&
      !chatState.messagesByConversation[chatState.activeConversationId] &&
      chatState.loadingMessagesFor !== chatState.activeConversationId
    ) {
      loadConversationMessages(chatState.activeConversationId);
    }
  }, [
    chatState.conversationsLoaded,
    chatState.activeConversationId,
    chatState.messagesByConversation,
    chatState.loadingMessagesFor,
    loadConversationMessages,
  ]);

  const activeConv =
    chatState.conversations.find((c) => c.id === chatState.activeConversationId) || null;
  const activeMessages = chatState.activeConversationId
    ? chatState.messagesByConversation[chatState.activeConversationId] || []
    : [];
  const loadingMessages =
    Boolean(chatState.activeConversationId) &&
    chatState.loadingMessagesFor === chatState.activeConversationId;

  const { question, asOf, contextFilter } = chatState.draft;

  const setDraftField = (field, val) => {
    setChatState((prev) => ({
      ...prev,
      sendError: "",
      draft: {
        ...prev.draft,
        [field]: val,
      },
    }));
  };

  const handleNewConversation = async () => {
    if (creatingConv) return;
    setActionError("");
    setCreatingConv(true);
    try {
      await createConversation();
      notify({ title: "New chat started", tone: "info", durationMs: 2500 });
    } catch (err) {
      setActionError(err.message || "Failed to create conversation.");
    } finally {
      setCreatingConv(false);
    }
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

  const handleConfirmDelete = async () => {
    if (!deleteTarget || deleteBusy) return;
    setActionError("");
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
      setActionError(err.message || "Failed to delete conversation.");
    } finally {
      setDeleteBusy(false);
    }
  };

  const submitQuestion = async () => {
    if (chatState.sending) return;
    if (!question.trim()) {
      setChatState((prev) => ({
        ...prev,
        sendError: "Please enter a question to ask MemoryMesh.",
      }));
      return;
    }
    setActionError("");
    try {
      await sendMessage({
        question: question.trim(),
        as_of: asOf.trim() || null,
        context: contextFilter.trim() || null,
      });
    } catch {
      // Error surfaced via chatState.sendError
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    submitQuestion();
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submitQuestion();
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      {/* Persistent Conversation Sidebar */}
      <aside className="lg:col-span-4 xl:col-span-3 rounded-[12px] border border-[#202534] bg-[#0d0f15] p-3.5 flex flex-col gap-3 lg:max-h-[calc(100dvh-5.5rem)] lg:sticky lg:top-16">
        <div className="flex items-center justify-between gap-2 px-0.5">
          <div>
            <h2 className="text-[13px] font-semibold text-[#f1f4f9]">Conversations</h2>
            <p className="text-[11px] text-[#8a94aa] mm-tabular">
              {chatState.conversations.length} saved
            </p>
          </div>
          <Button
            variant="primary"
            size="xs"
            disabled={creatingConv}
            onClick={handleNewConversation}
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            New Chat
          </Button>
        </div>

        <ErrorBanner
          message={chatState.conversationsError}
          onRetry={loadConversations}
        />
        <ErrorBanner message={actionError} />

        <div className="flex-1 overflow-y-auto space-y-1.5 pr-0.5 min-h-[120px]">
          {chatState.conversationsLoading && !chatState.conversationsLoaded ? (
            <div className="space-y-2 py-2" role="status" aria-label="Loading conversations">
              <div className="mm-skeleton h-12 rounded-[9px]" />
              <div className="mm-skeleton h-12 rounded-[9px]" />
              <div className="mm-skeleton h-12 rounded-[9px]" />
            </div>
          ) : chatState.conversations.length === 0 ? (
            <div className="rounded-[10px] border border-dashed border-[#272e40] bg-[#10131b] p-4 text-center text-xs text-[#8a94aa] leading-relaxed">
              No saved conversations yet. Start a new chat or ask a question.
            </div>
          ) : (
            chatState.conversations.map((conv) => {
              const isSelected = conv.id === chatState.activeConversationId;
              const isEditing = renamingId === conv.id;

              return (
                <div
                  key={conv.id}
                  className={`group rounded-[9px] border p-2.5 transition-colors ${
                    isSelected
                      ? "border-[#5ea2ff]/45 bg-[#5ea2ff]/10"
                      : "border-[#1c212f] bg-[#12151d] hover:border-[#2c3347] hover:bg-[#171b26]"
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
                        className="flex-1 min-w-0 rounded-[6px] border border-[#32394f] bg-[#0b0d13] px-2 py-1 text-xs text-[#f1f4f9]"
                      />
                      <button
                        type="submit"
                        disabled={renameBusy}
                        aria-label="Save conversation name"
                        className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded text-emerald-300 hover:bg-[#1c212f]"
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
                        className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded text-[#8a94aa] hover:bg-[#1c212f] hover:text-white"
                      >
                        <X className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </form>
                  ) : (
                    <div className="flex items-start justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => selectConversation(conv.id)}
                        className="flex-1 min-w-0 text-left"
                      >
                        <div className="text-[12.5px] font-medium text-[#f1f4f9] truncate">
                          {conv.title}
                        </div>
                        <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-[#8a94aa] mm-tabular">
                          <span>{conv.message_count || 0} turns</span>
                          <span aria-hidden="true">·</span>
                          <span className="truncate">{formatTimestamp(conv.updated_at)}</span>
                        </div>
                      </button>
                      <div className="flex items-center gap-0.5 shrink-0">
                        <button
                          type="button"
                          aria-label={`Rename ${conv.title}`}
                          onClick={() => {
                            setRenamingId(conv.id);
                            setRenameText(conv.title);
                          }}
                          className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded-[6px] text-[#8a94aa] hover:bg-[#1c212f] hover:text-white"
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete ${conv.title}`}
                          onClick={() => setDeleteTarget(conv)}
                          className="min-h-[26px] min-w-[26px] inline-flex items-center justify-center rounded-[6px] text-[#8a94aa] hover:bg-[#1c212f] hover:text-rose-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Primary Conversation Canvas */}
      <div className="lg:col-span-8 xl:col-span-9 flex flex-col gap-4 min-w-0">
        {/* Conversation Header */}
        <section className="rounded-[12px] border border-[#202534] bg-[#12151d] px-5 py-3.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <MessageSquare className="h-4 w-4 shrink-0 text-[#5ea2ff]" aria-hidden="true" />
            <h2 id="chat-heading" className="text-[15px] font-semibold text-[#f1f4f9] truncate">
              {activeConv ? activeConv.title : "New Grounded Session"}
            </h2>
          </div>
          {activeConv && (
            <span className="mm-mono rounded-[6px] border border-[#252b3b] bg-[#0b0d13] px-2 py-0.5 text-[11px] text-[#8a94aa]">
              ID: {activeConv.id.slice(0, 8)}
            </span>
          )}
        </section>

        {/* Thread History Area (Primary Focus) */}
        <section className="space-y-4" aria-live="polite">
          <ErrorBanner
            message={chatState.messagesError}
            onRetry={() =>
              chatState.activeConversationId &&
              loadConversationMessages(chatState.activeConversationId, { force: true })
            }
          />

          {loadingMessages ? (
            <SkeletonList rows={2} />
          ) : activeMessages.length === 0 ? (
            <EmptyState
              icon={MessageSquare}
              title="Ask MemoryMesh anything stored in your knowledge graph"
              description="Questions are grounded strictly against active, historical, and disputed records with full source citations."
              action={
                <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => setDraftField("question", prompt)}
                      className="rounded-full border border-[#32394f] bg-[#171b26] px-3 py-1.5 text-xs text-[#b6c0d4] hover:border-[#5ea2ff]/50 hover:text-[#f1f4f9] transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              }
            />
          ) : (
            activeMessages.map((item) => (
              <ChatTurnCard key={item.id} item={item} defaultExpanded />
            ))
          )}
        </section>

        {/* Polished Message Composer */}
        <section className="rounded-[12px] border border-[#2b3246] bg-[#12151d] p-4 shadow-[0_6px_24px_rgb(0_0_0_/_0.35)]">
          <form onSubmit={handleSubmit} aria-labelledby="chat-heading" className="space-y-3">
            <div className="space-y-1.5">
              <label htmlFor="chat-question" className="block text-xs font-medium text-[#b6c0d4]">
                Question
              </label>
              <div className="flex flex-col sm:flex-row gap-2.5">
                <input
                  id="chat-question"
                  name="question"
                  type="text"
                  value={question}
                  onChange={(e) => setDraftField("question", e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about current facts, historical changes, or conflicts..."
                  className="flex-1 min-w-0 rounded-[9px] border border-[#32394f] bg-[#0b0d13] px-3.5 py-2.5 text-sm text-[#f1f4f9] placeholder:text-[#78829a]"
                />
                <Button
                  variant="primary"
                  size="md"
                  type="submit"
                  disabled={chatState.sending}
                  className="shrink-0"
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  {chatState.sending ? "Retrieving..." : "Ask MemoryMesh"}
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
              <div>
                <label htmlFor="chat-as-of" className="block text-[11px] text-[#8a94aa] mb-1">
                  As Of Date / Month (Optional)
                </label>
                <input
                  id="chat-as-of"
                  name="as_of"
                  type="text"
                  value={asOf}
                  onChange={(e) => setDraftField("asOf", e.target.value)}
                  placeholder="e.g. 2026-02-15 or February"
                  className="w-full rounded-[8px] border border-[#2a3042] bg-[#0b0d13] px-3 py-1.5 text-xs text-[#f1f4f9] placeholder:text-[#6f788f]"
                />
              </div>

              <div>
                <label htmlFor="chat-context" className="block text-[11px] text-[#8a94aa] mb-1">
                  Context Filter (Optional)
                </label>
                <input
                  id="chat-context"
                  name="context"
                  type="text"
                  value={contextFilter}
                  onChange={(e) => setDraftField("contextFilter", e.target.value)}
                  placeholder="e.g. production, general, staging"
                  className="w-full rounded-[8px] border border-[#2a3042] bg-[#0b0d13] px-3 py-1.5 text-xs text-[#f1f4f9] placeholder:text-[#6f788f]"
                />
              </div>
            </div>

            <div className="flex items-center justify-between text-[11px] text-[#78829a]">
              <span className="inline-flex items-center gap-1.5">
                Press <Kbd>↵</Kbd> to send grounded query
              </span>
              {chatState.sending && (
                <span className="text-[#5ea2ff]">Validating evidence against SQLite…</span>
              )}
            </div>

            <ErrorBanner message={chatState.sendError} />
          </form>
        </section>
      </div>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Conversation?"
        message={
          deleteTarget
            ? `Delete "${deleteTarget.title}" and its saved Q&A history? Your stored knowledge memories and sources will not be affected.`
            : ""
        }
        confirmLabel="Delete Conversation"
        destructive
        busy={deleteBusy}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
}
