import assert from "node:assert/strict";
import test from "node:test";

import { api } from "../src/services/api.js";
import { formatRelativeTime } from "../src/utils/formatDate.js";
import { layoutGraph, NODE_WIDTH } from "../src/utils/graphLayout.js";
import {
  buildSearchString,
  DEFAULT_ROUTE,
  isValidRoute,
  readSearchDict,
  resolveInitialLocation,
  VALID_ROUTES,
} from "../src/utils/router.js";
import {
  clampSidebarWidth,
  readStoredSidebarCollapsed,
  readStoredSidebarWidth,
  SIDEBAR_COLLAPSED_STORAGE_KEY,
  SIDEBAR_DEFAULT_WIDTH,
  SIDEBAR_MAX_WIDTH,
  SIDEBAR_MIN_WIDTH,
  SIDEBAR_WIDTH_STORAGE_KEY,
} from "../src/utils/sidebar.js";

test("api.ingestFile sends observed_at when provided and omits when empty", async () => {
  const captured = [];
  const origFetch = globalThis.fetch;
  globalThis.fetch = async (_url, opts) => {
    captured.push(opts.body);
    return new Response(JSON.stringify({ ok: true }), {
      status: 201,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    const blob = new Blob(["Server A uses Go."], { type: "text/plain" });
    await api.ingestFile({
      file: blob,
      source_type: "document",
      source_name: "notes.txt",
      observed_at: "2026-02-15",
    });
    assert.equal(captured[0].get("observed_at"), "2026-02-15");
    assert.equal(captured[0].get("source_name"), "notes.txt");

    await api.ingestFile({
      file: blob,
      source_type: "document",
      source_name: "notes.txt",
      observed_at: null,
    });
    assert.equal(captured[1].get("observed_at"), null);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("layoutGraph separates CONTEXT and CONFLICT columns without overlap in larger graphs", () => {
  const nodes = [];
  for (let i = 0; i < 8; i += 1) {
    nodes.push({ id: `ctx-${i}`, node_type: "CONTEXT", label: `context_${i}` });
  }
  for (let i = 0; i < 4; i += 1) {
    nodes.push({ id: `conf-${i}`, node_type: "CONFLICT", label: `conflict_${i}` });
  }
  nodes.push({ id: "ent-1", node_type: "ENTITY", label: "Server A" });
  nodes.push({ id: "mem-1", node_type: "MEMORY", label: "db=postgres", status: "ACTIVE" });
  nodes.push({ id: "src-1", node_type: "SOURCE", label: "report.md" });

  const { flowNodes } = layoutGraph(nodes, []);
  const contextNodes = flowNodes.filter((n) => n.id.startsWith("ctx-"));
  const conflictNodes = flowNodes.filter((n) => n.id.startsWith("conf-"));

  for (const ctx of contextNodes) {
    for (const conf of conflictNodes) {
      const horizontalDisjoint =
        ctx.position.x + NODE_WIDTH <= conf.position.x ||
        conf.position.x + NODE_WIDTH <= ctx.position.x;
      assert.equal(horizontalDisjoint, true);
    }
  }
});

test("router resolves direct routes, preserves query params, and restores saved route or /chat default", () => {
  assert.equal(DEFAULT_ROUTE, "/chat");
  for (const route of VALID_ROUTES) {
    assert.equal(isValidRoute(route), true);
    const direct = resolveInitialLocation(route, "?entity=Atlas", "/input");
    assert.deepEqual(direct, { route, search: "?entity=Atlas", needsReplace: false });
  }

  // Root restores saved valid route (with query params), never forcing /input
  assert.deepEqual(resolveInitialLocation("/", "", "/memories?status=ACTIVE"), {
    route: "/memories",
    search: "?status=ACTIVE",
    needsReplace: true,
  });

  // Root or unknown route falls back to /chat
  assert.deepEqual(resolveInitialLocation("/", "", ""), {
    route: "/chat",
    search: "",
    needsReplace: true,
  });
  assert.deepEqual(resolveInitialLocation("/unknown-path", "", ""), {
    route: "/chat",
    search: "",
    needsReplace: true,
  });

  // Trailing slash normalizes cleanly
  assert.deepEqual(resolveInitialLocation("/timeline/", "?entity=e1", ""), {
    route: "/timeline",
    search: "?entity=e1",
    needsReplace: true,
  });

  // Query param helpers preserve values and omit empties
  const qs = buildSearchString({ entity: "Project Atlas", status: "", date: "2026-04" });
  assert.equal(qs, "?entity=Project+Atlas&date=2026-04");
  assert.deepEqual(readSearchDict(qs), { entity: "Project Atlas", date: "2026-04" });
});

test("api conversation endpoints send expected methods, URLs, and payloads", async () => {
  const calls = [];
  const origFetch = globalThis.fetch;
  globalThis.fetch = async (url, opts = {}) => {
    calls.push({ url, method: opts.method || "GET", body: opts.body || null });
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    await api.listConversations();
    await api.createConversation("Atlas Q&A");
    await api.getConversation("conv-1");
    await api.renameConversation("conv-1", "Renamed Thread");
    await api.sendConversationMessage("conv-1", {
      question: "Who leads Atlas?",
      as_of: "2026-02",
      context: "team",
    });
    await api.deleteConversation("conv-1");

    assert.equal(calls[0].url, "/api/conversations");
    assert.equal(calls[0].method, "GET");

    assert.equal(calls[1].url, "/api/conversations");
    assert.equal(calls[1].method, "POST");
    assert.deepEqual(JSON.parse(calls[1].body), { title: "Atlas Q&A" });

    assert.equal(calls[2].url, "/api/conversations/conv-1");
    assert.equal(calls[2].method, "GET");

    assert.equal(calls[3].url, "/api/conversations/conv-1");
    assert.equal(calls[3].method, "PATCH");
    assert.deepEqual(JSON.parse(calls[3].body), { title: "Renamed Thread" });

    assert.equal(calls[4].url, "/api/conversations/conv-1/messages");
    assert.equal(calls[4].method, "POST");
    assert.deepEqual(JSON.parse(calls[4].body), {
      question: "Who leads Atlas?",
      as_of: "2026-02",
      context: "team",
    });

    assert.equal(calls[5].url, "/api/conversations/conv-1");
    assert.equal(calls[5].method, "DELETE");
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("sidebar width clamping and persistence helpers enforce bounds and restore state", () => {
  assert.equal(clampSidebarWidth(100), SIDEBAR_MIN_WIDTH);
  assert.equal(clampSidebarWidth(600), SIDEBAR_MAX_WIDTH);
  assert.equal(clampSidebarWidth(315.6), 316);
  assert.equal(clampSidebarWidth("invalid"), SIDEBAR_DEFAULT_WIDTH);

  const backing = new Map();
  const mockStorage = {
    getItem: (k) => (backing.has(k) ? backing.get(k) : null),
    setItem: (k, v) => backing.set(k, String(v)),
  };

  assert.equal(readStoredSidebarWidth(mockStorage), SIDEBAR_DEFAULT_WIDTH);
  assert.equal(readStoredSidebarCollapsed(mockStorage), false);

  mockStorage.setItem(SIDEBAR_WIDTH_STORAGE_KEY, "340");
  mockStorage.setItem(SIDEBAR_COLLAPSED_STORAGE_KEY, "true");
  assert.equal(readStoredSidebarWidth(mockStorage), 340);
  assert.equal(readStoredSidebarCollapsed(mockStorage), true);

  mockStorage.setItem(SIDEBAR_WIDTH_STORAGE_KEY, "120");
  assert.equal(readStoredSidebarWidth(mockStorage), SIDEBAR_MIN_WIDTH);
});

test("formatRelativeTime returns compact readable labels", () => {
  const now = Date.now();
  assert.equal(formatRelativeTime(new Date(now - 10_000).toISOString()), "Just now");
  assert.equal(formatRelativeTime(new Date(now - 5 * 60_000).toISOString()), "5m ago");
  assert.equal(formatRelativeTime(""), "");
});
