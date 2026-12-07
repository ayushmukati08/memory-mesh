import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ChevronDown,
  ChevronRight,
  FileText,
  MessageSquare,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useWorkspace } from "../context/WorkspaceContext";
import { StatusBadge } from "../components/StatusBadge";
import {
  Button,
  EmptyState,
  ErrorBanner,
  Kbd,
  SkeletonList,
} from "../components/UiPrimitives";
import { formatShortTimestamp } from "../utils/formatDate";

const STARTER_PROMPTS = [
  "Which programming language does Project Atlas use?",
  "Who was the original lead of Project Atlas?",
  "What happened to Project Atlas's database?",
];

function ChatTurnCard({ item, defaultExpanded = false }) {
  const [showEvidence, setShowEvidence] = useState(defaultExpanded);
  const resp = item.response || {};
  const memories = resp.memories_used || [];
  const sources = resp.sources || [];
  const confidence = Number(resp.confidence ?? item.confidence ?? 0);

  return (
    <article className="py-4 border-b border-[#EFECE6] last:border-b-0 space-y-3.5">
      {/* User Prompt Bubble */}
      <div className="flex justify-end">
        <div className="max-w-[88%] sm:max-w-[75%] rounded-2xl rounded-tr-sm bg-[#F3F2EE] px-4 py-2.5 text-[14.5px] font-medium text-[#292927] leading-snug break-words">
          {item.question}
        </div>
      </div>

      {/* Assistant Grounded Prose Answer (open on #FAF9F6) */}
      <div className="flex items-start gap-3">
        <span className="mt-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#E8F0EC] text-[#477B70]">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
        <div className="flex-1 min-w-0 space-y-2.5">
          <p className="text-[15px] text-[#292927] leading-[1.7] whitespace-pre-wrap max-w-[72ch] break-words">
            {resp.answer || item.answer}
          </p>

          {resp.uncertainty_warnings?.length > 0 && (
            <div className="rounded-[8px] border border-[#EBD4A7] bg-[#FBF4E4] px-3 py-2 text-xs text-[#8F6018] flex items-start gap-2 max-w-[72ch]">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-[#8F6018]" aria-hidden="true" />
              <ul className="space-y-0.5">
                {resp.uncertainty_warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Quiet Metadata & Expandable Evidence Toggle */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
            <button
              type="button"
              aria-expanded={showEvidence}
              onClick={() => setShowEvidence((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#E9E7E0] bg-[#FFFFFF] px-2.5 py-1 text-[11px] font-medium text-[#5C5B55] hover:border-[#DCDAD1] hover:text-[#292927] transition-colors min-h-[28px]"
            >
              {showEvidence ? (
                <ChevronDown className="h-3 w-3 text-[#77766F]" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-3 w-3 text-[#77766F]" aria-hidden="true" />
              )}
              <span>
                Evidence &amp; Sources ({memories.length} memories · {sources.length} sources)
              </span>
            </button>

            <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#68675F] mm-tabular">
              {resp.query_intent?.intent && (
                <span className="mm-mono text-[#5C5B55]">intent: {resp.query_intent.intent}</span>
              )}
              {resp.query_intent?.intent && <span aria-hidden="true">·</span>}
              <span>
                confidence <strong className="text-[#292927] mm-mono font-semibold">{confidence.toFixed(2)}</strong>
              </span>
              {item.created_at && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="text-[#68675F]">{formatShortTimestamp(item.created_at)}</span>
                </>
              )}
            </div>
          </div>

          {showEvidence && (
            <div className="mt-2 grid grid-cols-1 md:grid-cols-2 gap-3 rounded-[10px] border border-[#E9E7E0] bg-[#FFFFFF] p-3.5 text-xs">
              <div className="space-y-2">
                <div className="text-[10.5px] font-semibold uppercase tracking-wider text-[#68675F] flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#477B70]" aria-hidden="true" />
                  Supporting Memories ({memories.length})
                </div>
                {memories.length ? (
                  <ul className="space-y-2">
                    {memories.map((m) => (
                      <li
                        key={m.id}
                        className="border-b border-[#EFECE6] pb-2 last:border-0 last:pb-0 space-y-1"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-medium text-[#292927] leading-snug">
                            {m.entity_name || m.entity_id}:{" "}
                            <span className="mm-mono text-[11px] text-[#477B70]">{m.attribute}</span> ={" "}
                            <span className="text-[#2E6F56] font-semibold">{m.value}</span>
                          </span>
                          <StatusBadge value={m.status} />
                        </div>
                        <div className="text-[11px] text-[#68675F] mm-mono">
                          context: {m.context} · valid: {m.valid_from || "—"} →{" "}
                          {m.valid_to || "Present"}
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[#77766F]">None</p>
                )}
              </div>

              <div className="space-y-2 md:border-s md:border-[#EFECE6] md:ps-3.5">
                <div className="text-[10.5px] font-semibold uppercase tracking-wider text-[#68675F] flex items-center gap-1.5">
                  <FileText className="h-3.5 w-3.5 text-[#477B70]" aria-hidden="true" />
                  Source References ({sources.length})
                </div>
                {sources.length ? (
                  <ul className="space-y-2">
                    {sources.map((s) => (
                      <li
                        key={s.source_id || s.id}
                        className="border-b border-[#EFECE6] pb-2 last:border-0 last:pb-0 space-y-1"
                      >
                        <div className="font-medium text-[#292927]">
                          {s.source_name}{" "}
                          <span className="mm-mono text-[10px] text-[#68675F]">
                            ({s.source_type})
                          </span>
                        </div>
                        <blockquote className="text-[11px] text-[#5C5B55] italic leading-relaxed border-s-2 border-[#477B70]/40 ps-2.5">
                          &ldquo;{s.original_content}&rdquo;
                        </blockquote>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[#77766F]">No source citations</p>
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
    sendMessage,
  } = useWorkspace();

  const [isScrolledUp, setIsScrolledUp] = useState(false);

  const scrollAreaRef = useRef(null);
  const textareaRef = useRef(null);
  const wasNearBottomRef = useRef(true);
  const justSentRef = useRef(false);
  const loadedConvIdRef = useRef("");
  const prevMsgCountRef = useRef(0);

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

  // Auto-grow multi-line composer textarea cleanly up to 160px without shifting page layout
  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [question]);

  // Controlled scroll-to-bottom: scroll on conversation load or new user message, never override manual scroll during resize
  useEffect(() => {
    const scroller = scrollAreaRef.current;
    if (!scroller || loadingMessages) return;

    const currentConvId = chatState.activeConversationId || "__none__";
    const convChanged = loadedConvIdRef.current !== currentConvId;
    const msgIncreased = activeMessages.length > prevMsgCountRef.current;

    if (convChanged) {
      loadedConvIdRef.current = currentConvId;
      prevMsgCountRef.current = activeMessages.length;
      if (activeMessages.length > 0) {
        scroller.scrollTop = scroller.scrollHeight;
        wasNearBottomRef.current = true;
        setIsScrolledUp(false);
      } else {
        wasNearBottomRef.current = true;
        setIsScrolledUp(false);
      }
      return;
    }

    if (msgIncreased) {
      prevMsgCountRef.current = activeMessages.length;
      if (justSentRef.current || wasNearBottomRef.current) {
        justSentRef.current = false;
        scroller.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" });
        wasNearBottomRef.current = true;
        setIsScrolledUp(false);
      }
    } else {
      prevMsgCountRef.current = activeMessages.length;
    }
  }, [chatState.activeConversationId, activeMessages.length, loadingMessages]);

  const handleScroll = () => {
    const scroller = scrollAreaRef.current;
    if (!scroller) return;
    const distanceFromBottom =
      scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight;
    const nearBottom = distanceFromBottom <= 96;
    wasNearBottomRef.current = nearBottom;
    setIsScrolledUp(!nearBottom && scroller.scrollHeight > scroller.clientHeight + 120);
  };

  const scrollToLatest = () => {
    const scroller = scrollAreaRef.current;
    if (!scroller) return;
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" });
    wasNearBottomRef.current = true;
    setIsScrolledUp(false);
  };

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

  const submitQuestion = async () => {
    if (chatState.sending) return;
    if (!question.trim()) {
      setChatState((prev) => ({
        ...prev,
        sendError: "Please enter a question to ask MemoryMesh.",
      }));
      return;
    }
    justSentRef.current = true;
    try {
      await sendMessage({
        question: question.trim(),
        as_of: asOf.trim() || null,
        context: contextFilter.trim() || null,
      });
    } catch {
      justSentRef.current = false;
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
    <div className="flex-1 min-h-0 flex flex-col w-full bg-[#FAF9F6]">
      {/* Compact Active Conversation Title Bar */}
      <div className="shrink-0 border-b border-[#EFECE6] px-4 sm:px-6 py-2">
        <div className="max-w-3xl mx-auto flex items-center gap-2 min-w-0">
          <MessageSquare className="h-4 w-4 shrink-0 text-[#477B70]" aria-hidden="true" />
          <h2 id="chat-heading" className="text-[14px] sm:text-[15px] font-semibold text-[#292927] truncate">
            {activeConv ? activeConv.title : "New Grounded Session"}
          </h2>
        </div>
      </div>

      {/* Independently Scrollable Message Stream */}
      <section
        ref={scrollAreaRef}
        onScroll={handleScroll}
        aria-live="polite"
        className="flex-1 min-h-0 overflow-y-auto mm-scroll-region px-4 sm:px-6 py-4"
      >
        <div className="max-w-3xl mx-auto w-full min-h-full flex flex-col">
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
            <div className="flex-1 flex items-center justify-center py-6">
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
                        className="rounded-full border border-[#E9E7E0] bg-[#FFFFFF] px-3 py-1.5 text-xs text-[#5C5B55] hover:border-[#477B70]/50 hover:text-[#292927] transition-colors"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                }
              />
            </div>
          ) : (
            <div className="pb-2">
              {activeMessages.map((item) => (
                <ChatTurnCard key={item.id} item={item} defaultExpanded={false} />
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Bottom-Anchored Steady Composer */}
      <div className="shrink-0 relative w-full px-3 sm:px-6 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom,0px))] bg-[#FAF9F6] border-t border-[#EFECE6]/70">
        {isScrolledUp && (
          <div className="pointer-events-none absolute -top-11 inset-x-0 flex justify-center">
            <button
              type="button"
              onClick={scrollToLatest}
              aria-label="Scroll to latest messages"
              className="pointer-events-auto inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#DCDAD1] bg-[#FFFFFF] text-[#5C5B55] shadow-[0_2px_8px_rgb(41_41_39_/_0.1)] hover:text-[#292927] hover:border-[#C6C3B8] transition-colors"
            >
              <ArrowDown className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        )}

        <section className="max-w-3xl w-full mx-auto rounded-[14px] border border-[#E9E7E0] bg-[#FFFFFF] p-2.5 sm:p-3.5 shadow-[0_2px_10px_rgb(41_41_39_/_0.05)]">
          <form onSubmit={handleSubmit} aria-labelledby="chat-heading" className="space-y-2">
            <div>
              <label htmlFor="chat-question" className="visually-hidden">
                Question
              </label>
              <div className="flex items-end gap-2">
                <textarea
                  ref={textareaRef}
                  id="chat-question"
                  name="question"
                  rows={1}
                  value={question}
                  onChange={(e) => setDraftField("question", e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about current facts, historical changes, or conflicts..."
                  className="mm-chat-textarea flex-1 min-w-0 min-h-[40px] rounded-[9px] border border-[#E9E7E0] bg-[#FAF9F6] px-3 py-2 text-sm text-[#292927] leading-relaxed placeholder:text-[#77766F]"
                />
                <Button
                  variant="primary"
                  size="md"
                  type="submit"
                  disabled={chatState.sending}
                  aria-label="Ask MemoryMesh"
                  className="shrink-0 min-h-[40px]"
                >
                  <Send className="h-3.5 w-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline">
                    {chatState.sending ? "Retrieving..." : "Ask MemoryMesh"}
                  </span>
                  <span className="sm:hidden">
                    {chatState.sending ? "..." : "Ask"}
                  </span>
                </Button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1.5 border-t border-[#EFECE6]">
              <div className="flex items-center gap-1.5 min-w-0">
                <label htmlFor="chat-as-of" className="text-[11px] text-[#68675F] shrink-0">
                  As of
                </label>
                <input
                  id="chat-as-of"
                  name="as_of"
                  type="text"
                  value={asOf}
                  onChange={(e) => setDraftField("asOf", e.target.value)}
                  placeholder="2026-02-15"
                  className="w-full min-w-0 rounded-[7px] border border-[#E9E7E0] bg-[#FAF9F6] px-2 py-1 text-xs text-[#292927] placeholder:text-[#77766F]"
                />
              </div>

              <div className="flex items-center gap-1.5 min-w-0">
                <label htmlFor="chat-context" className="text-[11px] text-[#68675F] shrink-0">
                  Context
                </label>
                <input
                  id="chat-context"
                  name="context"
                  type="text"
                  value={contextFilter}
                  onChange={(e) => setDraftField("contextFilter", e.target.value)}
                  placeholder="production, general"
                  className="w-full min-w-0 rounded-[7px] border border-[#E9E7E0] bg-[#FAF9F6] px-2 py-1 text-xs text-[#292927] placeholder:text-[#77766F]"
                />
              </div>
            </div>

            <div className="flex items-center justify-between text-[11px] text-[#68675F]">
              <span className="inline-flex items-center gap-1.5">
                Press <Kbd>↵</Kbd> to send · <Kbd>Shift+↵</Kbd> new line
              </span>
              {chatState.sending && (
                <span className="text-[#477B70] font-medium">Validating evidence against SQLite…</span>
              )}
            </div>

            <ErrorBanner message={chatState.sendError} />
          </form>
        </section>
      </div>
    </div>
  );
}
