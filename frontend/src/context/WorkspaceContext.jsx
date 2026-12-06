import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { api } from "../services/api";
import {
  buildSearchString,
  DEFAULT_ROUTE,
  LAST_ROUTE_STORAGE_KEY,
  readSearchDict,
  resolveInitialLocation,
} from "../utils/router";

const ACTIVE_CONV_STORAGE_KEY = "memorymesh:activeConversationId";
const INPUT_DRAFT_STORAGE_KEY = "memorymesh:inputDraft";
const ROUTE_SEARCH_STORAGE_KEY = "memorymesh:routeSearchMap";

const WorkspaceContext = createContext(null);

function safeReadJson(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function safeWriteJson(key, val) {
  try {
    window.localStorage.setItem(key, JSON.stringify(val));
  } catch {
    // Ignore storage quota errors
  }
}

function parseExplorerFromSearch(search) {
  const q = readSearchDict(search);
  return {
    filters: {
      entity: q.entity || "",
      attribute: q.attribute || "",
      status: q.status || "",
      context: q.context || "",
      date: q.date || "",
    },
    memoryId: q.memory || "",
  };
}

function parseConflictsFromSearch(search) {
  const q = readSearchDict(search);
  return q.status || "UNRESOLVED";
}

function parseTimelineFromSearch(search) {
  const q = readSearchDict(search);
  return {
    entityId: q.entity || "",
    dateFilter: q.date || "",
  };
}

function parseGraphFromSearch(search) {
  const q = readSearchDict(search);
  return {
    entityId: q.entity || "ALL",
    statusFilter: q.status || "ALL",
    searchText: q.q || "",
  };
}

export function WorkspaceProvider({ children }) {
  const savedLastRoute = (() => {
    try {
      return window.localStorage.getItem(LAST_ROUTE_STORAGE_KEY) || "";
    } catch {
      return "";
    }
  })();

  const initialLoc = resolveInitialLocation(
    window.location.pathname,
    window.location.search,
    savedLastRoute
  );

  const [locationState, setLocationState] = useState({
    route: initialLoc.route,
    search: initialLoc.search,
  });

  const routeSearchMapRef = useRef(safeReadJson(ROUTE_SEARCH_STORAGE_KEY, {}));

  useEffect(() => {
    const fullUrl = `${locationState.route}${locationState.search}`;
    if (initialLoc.needsReplace && window.location.pathname + window.location.search !== fullUrl) {
      window.history.replaceState({}, "", fullUrl);
    }
    routeSearchMapRef.current[locationState.route] = locationState.search;
    safeWriteJson(ROUTE_SEARCH_STORAGE_KEY, routeSearchMapRef.current);
    try {
      window.localStorage.setItem(LAST_ROUTE_STORAGE_KEY, fullUrl);
    } catch {
      // Ignore
    }
  }, []);

  // Global stats & health
  const [refreshKey, setRefreshKey] = useState(0);
  const [analytics, setAnalytics] = useState(null);
  const [health, setHealth] = useState(null);

  const refreshStats = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ status: "offline" }));
    api.analytics().then(setAnalytics).catch(() => {});
  }, [refreshKey]);

  // Memory Input draft & result (kept across page navigation & reloads for text draft)
  const savedInput = safeReadJson(INPUT_DRAFT_STORAGE_KEY, {});
  const [inputState, setInputState] = useState({
    content: savedInput.content || "",
    sourceType: savedInput.sourceType || "user_input",
    sourceName: savedInput.sourceName || "Web Console",
    observedAt: savedInput.observedAt || "",
    file: null,
    result: null,
  });

  useEffect(() => {
    safeWriteJson(INPUT_DRAFT_STORAGE_KEY, {
      content: inputState.content,
      sourceType: inputState.sourceType,
      sourceName: inputState.sourceName,
      observedAt: inputState.observedAt,
    });
  }, [
    inputState.content,
    inputState.sourceType,
    inputState.sourceName,
    inputState.observedAt,
  ]);

  // Memory Explorer state
  const initExplorer =
    initialLoc.route === "/memories"
      ? parseExplorerFromSearch(initialLoc.search)
      : parseExplorerFromSearch(routeSearchMapRef.current["/memories"] || "");
  const [explorerState, setExplorerState] = useState({
    filters: initExplorer.filters,
    memories: [],
    entities: [],
    selectedMemoryId: initExplorer.memoryId,
    selectedDetail: null,
    loaded: false,
  });

  // Conflict Explorer state
  const initConflictStatus =
    initialLoc.route === "/conflicts"
      ? parseConflictsFromSearch(initialLoc.search)
      : parseConflictsFromSearch(routeSearchMapRef.current["/conflicts"] || "");
  const [conflictState, setConflictState] = useState({
    statusFilter: initConflictStatus,
    conflicts: [],
    loaded: false,
  });

  // Timeline state
  const initTimeline =
    initialLoc.route === "/timeline"
      ? parseTimelineFromSearch(initialLoc.search)
      : parseTimelineFromSearch(routeSearchMapRef.current["/timeline"] || "");
  const [timelineState, setTimelineState] = useState({
    entities: [],
    selectedEntityId: initTimeline.entityId,
    dateFilter: initTimeline.dateFilter,
    timelineData: null,
    loadedEntities: false,
  });

  // Knowledge Graph state (data & filters live here so Graph component unmounts cleanly)
  const initGraph =
    initialLoc.route === "/graph"
      ? parseGraphFromSearch(initialLoc.search)
      : parseGraphFromSearch(routeSearchMapRef.current["/graph"] || "");
  const [graphState, setGraphState] = useState({
    entities: [],
    selectedEntityId: initGraph.entityId,
    statusFilter: initGraph.statusFilter,
    searchText: initGraph.searchText,
    graphData: { nodes: [], edges: [] },
    loadedKey: "",
  });

  // Persistent Chat state
  const initChatConvId = (() => {
    if (initialLoc.route === "/chat") {
      const q = readSearchDict(initialLoc.search);
      if (q.c) return q.c;
    }
    try {
      return window.localStorage.getItem(ACTIVE_CONV_STORAGE_KEY) || "";
    } catch {
      return "";
    }
  })();

  // Persistent Chat refs to avoid React 19 deferred updater mutation inside async flows
  const activeConvIdRef = useRef(initChatConvId);
  const conversationsRef = useRef([]);

  const [chatState, setChatState] = useState({
    conversations: [],
    conversationsLoaded: false,
    conversationsLoading: false,
    conversationsError: "",
    activeConversationId: initChatConvId,
    messagesByConversation: {},
    loadingMessagesFor: "",
    messagesError: "",
    sending: false,
    sendError: "",
    draft: {
      question: "",
      asOf: "",
      contextFilter: "",
    },
  });

  useEffect(() => {
    activeConvIdRef.current = chatState.activeConversationId;
  }, [chatState.activeConversationId]);

  useEffect(() => {
    conversationsRef.current = chatState.conversations;
  }, [chatState.conversations]);

  const syncStateFromLocation = useCallback((nextRoute, nextSearch) => {
    if (nextRoute === "/chat") {
      const q = readSearchDict(nextSearch);
      if (q.c) {
        setChatState((prev) => ({
          ...prev,
          activeConversationId: q.c,
        }));
      }
    } else if (nextRoute === "/memories") {
      const parsed = parseExplorerFromSearch(nextSearch);
      setExplorerState((prev) => ({
        ...prev,
        filters: parsed.filters,
        selectedMemoryId: parsed.memoryId,
      }));
    } else if (nextRoute === "/conflicts") {
      const statusFilter = parseConflictsFromSearch(nextSearch);
      setConflictState((prev) => ({ ...prev, statusFilter }));
    } else if (nextRoute === "/timeline") {
      const parsed = parseTimelineFromSearch(nextSearch);
      setTimelineState((prev) => ({
        ...prev,
        selectedEntityId: parsed.entityId || prev.selectedEntityId,
        dateFilter: parsed.dateFilter,
      }));
    } else if (nextRoute === "/graph") {
      const parsed = parseGraphFromSearch(nextSearch);
      setGraphState((prev) => ({
        ...prev,
        selectedEntityId: parsed.entityId,
        statusFilter: parsed.statusFilter,
        searchText: parsed.searchText,
      }));
    }
  }, []);

  const persistRoute = useCallback((nextRoute, nextSearch) => {
    const full = `${nextRoute}${nextSearch}`;
    routeSearchMapRef.current[nextRoute] = nextSearch;
    safeWriteJson(ROUTE_SEARCH_STORAGE_KEY, routeSearchMapRef.current);
    try {
      window.localStorage.setItem(LAST_ROUTE_STORAGE_KEY, full);
    } catch {
      // Ignore
    }
  }, []);

  const navigate = useCallback(
    (targetRoute, paramsObj = null, { replace = false } = {}) => {
      const nextSearch =
        paramsObj !== null
          ? buildSearchString(paramsObj)
          : routeSearchMapRef.current[targetRoute] || "";
      const fullUrl = `${targetRoute}${nextSearch}`;

      if (window.location.pathname + window.location.search !== fullUrl) {
        if (replace) {
          window.history.replaceState({}, "", fullUrl);
        } else {
          window.history.pushState({}, "", fullUrl);
        }
      }
      persistRoute(targetRoute, nextSearch);
      setLocationState({ route: targetRoute, search: nextSearch });
      syncStateFromLocation(targetRoute, nextSearch);
    },
    [persistRoute, syncStateFromLocation]
  );

  const updateRouteParams = useCallback(
    (paramsObj, { replace = true } = {}) => {
      setLocationState((prev) => {
        const nextSearch = buildSearchString(paramsObj);
        const fullUrl = `${prev.route}${nextSearch}`;
        if (window.location.pathname + window.location.search !== fullUrl) {
          if (replace) {
            window.history.replaceState({}, "", fullUrl);
          } else {
            window.history.pushState({}, "", fullUrl);
          }
        }
        persistRoute(prev.route, nextSearch);
        return { route: prev.route, search: nextSearch };
      });
    },
    [persistRoute]
  );

  useEffect(() => {
    const onPopState = () => {
      const resolved = resolveInitialLocation(
        window.location.pathname,
        window.location.search,
        DEFAULT_ROUTE
      );
      if (resolved.needsReplace) {
        window.history.replaceState({}, "", `${resolved.route}${resolved.search}`);
      }
      persistRoute(resolved.route, resolved.search);
      setLocationState({ route: resolved.route, search: resolved.search });
      syncStateFromLocation(resolved.route, resolved.search);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [persistRoute, syncStateFromLocation]);

  // Persistent Chat actions
  const setActiveConversationId = useCallback(
    (convId, { pushHistory = false } = {}) => {
      activeConvIdRef.current = convId || "";
      setChatState((prev) => ({
        ...prev,
        activeConversationId: convId || "",
        messagesError: "",
        sendError: "",
      }));
      try {
        if (convId) {
          window.localStorage.setItem(ACTIVE_CONV_STORAGE_KEY, convId);
        } else {
          window.localStorage.removeItem(ACTIVE_CONV_STORAGE_KEY);
        }
      } catch {
        // Ignore
      }
      const nextSearch = buildSearchString(convId ? { c: convId } : {});
      if (window.location.pathname === "/chat") {
        const fullUrl = `/chat${nextSearch}`;
        if (window.location.pathname + window.location.search !== fullUrl) {
          if (pushHistory) {
            window.history.pushState({}, "", fullUrl);
          } else {
            window.history.replaceState({}, "", fullUrl);
          }
        }
        persistRoute("/chat", nextSearch);
        setLocationState({ route: "/chat", search: nextSearch });
      } else {
        routeSearchMapRef.current["/chat"] = nextSearch;
        safeWriteJson(ROUTE_SEARCH_STORAGE_KEY, routeSearchMapRef.current);
      }
    },
    [persistRoute]
  );

  const loadConversationMessages = useCallback(async (conversationId, { force = false } = {}) => {
    if (!conversationId) return;
    setChatState((prev) => {
      if (!force && prev.messagesByConversation[conversationId]) {
        return prev;
      }
      return {
        ...prev,
        loadingMessagesFor: conversationId,
        messagesError: "",
      };
    });

    try {
      const data = await api.getConversation(conversationId);
      setChatState((prev) => ({
        ...prev,
        loadingMessagesFor: prev.loadingMessagesFor === conversationId ? "" : prev.loadingMessagesFor,
        messagesError: "",
        messagesByConversation: {
          ...prev.messagesByConversation,
          [conversationId]: data.messages || [],
        },
        conversations: prev.conversations.map((c) =>
          c.id === conversationId && data.conversation ? data.conversation : c
        ),
      }));
    } catch (err) {
      setChatState((prev) => ({
        ...prev,
        loadingMessagesFor: prev.loadingMessagesFor === conversationId ? "" : prev.loadingMessagesFor,
        messagesError: err.message || "Failed to load conversation messages.",
      }));
    }
  }, []);

  const loadConversations = useCallback(async () => {
    setChatState((prev) => ({
      ...prev,
      conversationsLoading: true,
      conversationsError: "",
    }));
    try {
      const res = await api.listConversations();
      const list = res.conversations || [];

      const urlConv =
        window.location.pathname === "/chat"
          ? readSearchDict(window.location.search).c || ""
          : "";
      let storedConv = "";
      try {
        storedConv = window.localStorage.getItem(ACTIVE_CONV_STORAGE_KEY) || "";
      } catch {
        storedConv = "";
      }
      const preferred = urlConv || activeConvIdRef.current || storedConv;
      const matched = list.find((c) => c.id === preferred);
      const chosenId = matched ? matched.id : list[0]?.id || "";

      conversationsRef.current = list;
      activeConvIdRef.current = chosenId;
      setChatState((prev) => ({
        ...prev,
        conversations: list,
        conversationsLoaded: true,
        conversationsLoading: false,
        conversationsError: "",
        activeConversationId: chosenId,
      }));

      setActiveConversationId(chosenId, { pushHistory: false });
      if (chosenId) {
        await loadConversationMessages(chosenId, { force: true });
      }
    } catch (err) {
      setChatState((prev) => ({
        ...prev,
        conversationsLoading: false,
        conversationsError: err.message || "Failed to load conversations.",
      }));
    }
  }, [loadConversationMessages, setActiveConversationId]);

  const selectConversation = useCallback(
    async (conversationId) => {
      setActiveConversationId(conversationId, { pushHistory: true });
      await loadConversationMessages(conversationId, { force: true });
    },
    [loadConversationMessages, setActiveConversationId]
  );

  const createConversation = useCallback(
    async (title = null) => {
      const res = await api.createConversation(title);
      const conv = res.conversation;
      setChatState((prev) => ({
        ...prev,
        conversations: [conv, ...prev.conversations],
        conversationsLoaded: true,
        messagesByConversation: {
          ...prev.messagesByConversation,
          [conv.id]: [],
        },
        messagesError: "",
        sendError: "",
      }));
      setActiveConversationId(conv.id, { pushHistory: true });
      return conv;
    },
    [setActiveConversationId]
  );

  const renameConversation = useCallback(async (conversationId, title) => {
    const res = await api.renameConversation(conversationId, title);
    const updated = res.conversation;
    setChatState((prev) => ({
      ...prev,
      conversations: prev.conversations.map((c) => (c.id === conversationId ? updated : c)),
    }));
    return updated;
  }, []);

  const deleteConversation = useCallback(
    async (conversationId) => {
      await api.deleteConversation(conversationId);
      const remaining = conversationsRef.current.filter((c) => c.id !== conversationId);
      const wasActive = activeConvIdRef.current === conversationId;
      const nextActiveId = wasActive ? remaining[0]?.id || "" : activeConvIdRef.current;

      conversationsRef.current = remaining;
      activeConvIdRef.current = nextActiveId;
      setChatState((prev) => {
        const { [conversationId]: _removed, ...restMsgs } = prev.messagesByConversation;
        const filtered = prev.conversations.filter((c) => c.id !== conversationId);
        return {
          ...prev,
          conversations: filtered,
          messagesByConversation: restMsgs,
          activeConversationId: nextActiveId,
        };
      });
      setActiveConversationId(nextActiveId, { pushHistory: false });
      if (nextActiveId) {
        await loadConversationMessages(nextActiveId, { force: true });
      }
    },
    [loadConversationMessages, setActiveConversationId]
  );

  const sendMessage = useCallback(
    async ({ question, as_of = null, context = null }) => {
      setChatState((prev) => ({ ...prev, sending: true, sendError: "" }));
      try {
        let targetId = activeConvIdRef.current;
        if (!targetId) {
          const created = await createConversation();
          targetId = created.id;
        }
        const res = await api.sendConversationMessage(targetId, {
          question,
          as_of,
          context,
        });
        const updatedConv = res.conversation;
        const savedMsg = res.message;

        setChatState((prev) => {
          const existing = prev.messagesByConversation[targetId] || [];
          const others = prev.conversations.filter((c) => c.id !== targetId);
          return {
            ...prev,
            sending: false,
            sendError: "",
            conversations: updatedConv ? [updatedConv, ...others] : prev.conversations,
            messagesByConversation: {
              ...prev.messagesByConversation,
              [targetId]: [...existing, savedMsg],
            },
            draft: {
              ...prev.draft,
              question: "",
            },
          };
        });
        refreshStats();
        return res;
      } catch (err) {
        setChatState((prev) => ({
          ...prev,
          sending: false,
          sendError: err.message || "Failed to send message.",
        }));
        throw err;
      }
    },
    [chatState.activeConversationId, createConversation, refreshStats]
  );

  const value = {
    route: locationState.route,
    search: locationState.search,
    navigate,
    updateRouteParams,
    refreshKey,
    refreshStats,
    analytics,
    health,
    inputState,
    setInputState,
    explorerState,
    setExplorerState,
    conflictState,
    setConflictState,
    timelineState,
    setTimelineState,
    graphState,
    setGraphState,
    chatState,
    setChatState,
    loadConversations,
    loadConversationMessages,
    selectConversation,
    createConversation,
    renameConversation,
    deleteConversation,
    sendMessage,
  };

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used inside WorkspaceProvider");
  }
  return ctx;
}
