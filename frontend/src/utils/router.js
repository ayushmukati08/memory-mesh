export const VALID_ROUTES = [
  "/chat",
  "/input",
  "/memories",
  "/conflicts",
  "/timeline",
  "/graph",
];

export const DEFAULT_ROUTE = "/chat";
export const LAST_ROUTE_STORAGE_KEY = "memorymesh:lastRoute";

export function normalizePathname(pathname) {
  if (!pathname || pathname === "/") return "/";
  const trimmed = pathname.replace(/\/+$/, "");
  return trimmed || "/";
}

export function isValidRoute(pathname) {
  return VALID_ROUTES.includes(normalizePathname(pathname));
}

export function resolveInitialLocation(pathname, search = "", savedRoute = "") {
  const norm = normalizePathname(pathname);
  if (isValidRoute(norm)) {
    return {
      route: norm,
      search: search || "",
      needsReplace: pathname !== norm,
    };
  }

  if (savedRoute) {
    try {
      const parsed = new URL(savedRoute, "http://localhost");
      const savedPath = normalizePathname(parsed.pathname);
      if (isValidRoute(savedPath)) {
        return {
          route: savedPath,
          search: parsed.search || "",
          needsReplace: true,
        };
      }
    } catch {
      // Ignore malformed stored route
    }
  }

  return {
    route: DEFAULT_ROUTE,
    search: "",
    needsReplace: true,
  };
}

export function buildSearchString(paramsObj) {
  const params = new URLSearchParams();
  Object.entries(paramsObj || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      params.set(k, String(v).trim());
    }
  });
  const str = params.toString();
  return str ? `?${str}` : "";
}

export function readSearchDict(search = "") {
  return Object.fromEntries(new URLSearchParams(search || ""));
}
