export const SIDEBAR_DEFAULT_WIDTH = 272;
export const SIDEBAR_MIN_WIDTH = 220;
export const SIDEBAR_MAX_WIDTH = 380;
export const SIDEBAR_COLLAPSED_WIDTH = 60;

export const SIDEBAR_WIDTH_STORAGE_KEY = "memorymesh:sidebarWidth";
export const SIDEBAR_COLLAPSED_STORAGE_KEY = "memorymesh:sidebarCollapsed";

export function clampSidebarWidth(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return SIDEBAR_DEFAULT_WIDTH;
  return Math.min(SIDEBAR_MAX_WIDTH, Math.max(SIDEBAR_MIN_WIDTH, Math.round(num)));
}

export function readStoredSidebarWidth(storage) {
  try {
    const store = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
    if (!store) return SIDEBAR_DEFAULT_WIDTH;
    const raw = store.getItem(SIDEBAR_WIDTH_STORAGE_KEY);
    return raw ? clampSidebarWidth(raw) : SIDEBAR_DEFAULT_WIDTH;
  } catch {
    return SIDEBAR_DEFAULT_WIDTH;
  }
}

export function readStoredSidebarCollapsed(storage) {
  try {
    const store = storage ?? (typeof window !== "undefined" ? window.localStorage : null);
    if (!store) return false;
    return store.getItem(SIDEBAR_COLLAPSED_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}
