const API_BASE = "/api";

async function request(path, options = {}) {
  const timeoutMs = options.timeoutMs ?? 30000;
  const deadlineSignal = AbortSignal.timeout(timeoutMs);
  const signal = options.signal
    ? AbortSignal.any([options.signal, deadlineSignal])
    : deadlineSignal;

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal,
    });
  } catch (err) {
    if (err?.name === "TimeoutError" || err?.name === "AbortError") {
      throw new Error("Request timed out while waiting for the backend server.", { cause: err });
    }
    throw new Error(err?.message || "Unable to reach the backend server.", { cause: err });
  }

  const rawText = await res.text();
  let data = {};
  if (rawText) {
    try {
      data = JSON.parse(rawText);
    } catch {
      data = {};
    }
  }

  if (!res.ok) {
    const backendError =
      (typeof data?.error === "string" && data.error.trim()) ||
      (data?.error && JSON.stringify(data.error)) ||
      (typeof data?.message === "string" && data.message.trim()) ||
      (typeof data?.detail === "string" && data.detail.trim()) ||
      (rawText && !rawText.trim().startsWith("<") ? rawText.trim() : "");
    const message =
      backendError ||
      (res.status >= 500
        ? `Backend server error or unreachable (HTTP ${res.status}).`
        : `Request failed with status ${res.status}`);
    throw new Error(message);
  }
  return data;
}

export const api = {
  health: () => request("/health"),

  analytics: () => request("/analytics"),

  ingestText: ({ content, source_type = "user_input", source_name = "Web Console", observed_at = null }) =>
    request("/memories", {
      method: "POST",
      timeoutMs: 60000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        content,
        source_type,
        source_name,
        ...(observed_at ? { observed_at } : {}),
      }),
    }),

  ingestFile: ({ file, source_type = "document", source_name = "", observed_at = null }) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("source_type", source_type);
    if (source_name) {
      formData.append("source_name", source_name);
    }
    if (observed_at) {
      formData.append("observed_at", observed_at);
    }
    return request("/memories", {
      method: "POST",
      timeoutMs: 60000,
      body: formData,
    });
  },

  listMemories: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== "") {
        qs.set(k, String(v).trim());
      }
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request(`/memories${suffix}`);
  },

  getMemoryDetail: (memoryId) => request(`/memories/${encodeURIComponent(memoryId)}`),

  listEntities: () => request("/entities"),

  getEntityHistory: (entityId) => request(`/entities/${encodeURIComponent(entityId)}/history`),

  getEntityGraph: (entityId) => request(`/entities/${encodeURIComponent(entityId)}/graph`),

  getFullGraph: () => request("/graph"),

  listConflicts: (status = "UNRESOLVED") =>
    request(`/conflicts?status=${encodeURIComponent(status)}`),

  resolveConflict: (conflictId, payload) =>
    request(`/conflicts/${encodeURIComponent(conflictId)}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  queryMemory: ({ question, as_of = null, context = null }) =>
    request("/query", {
      method: "POST",
      timeoutMs: 60000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        as_of: as_of || null,
        context: context || null,
      }),
    }),

  listOperations: () => request("/operations"),

  listConversations: () => request("/conversations"),

  createConversation: (title = null) =>
    request("/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(title ? { title } : {}),
    }),

  getConversation: (conversationId) =>
    request(`/conversations/${encodeURIComponent(conversationId)}`),

  renameConversation: (conversationId, title) =>
    request(`/conversations/${encodeURIComponent(conversationId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),

  deleteConversation: (conversationId) =>
    request(`/conversations/${encodeURIComponent(conversationId)}`, {
      method: "DELETE",
    }),

  sendConversationMessage: (conversationId, { question, as_of = null, context = null }) =>
    request(`/conversations/${encodeURIComponent(conversationId)}/messages`, {
      method: "POST",
      timeoutMs: 60000,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        as_of: as_of || null,
        context: context || null,
      }),
    }),
};
