/**
 * Format ISO date/datetime strings into compact UI labels without hiding plain calendar dates.
 */
export function formatTemporalValue(val, fallback = "—") {
  if (!val) return fallback;
  const s = String(val).trim();
  if (/^\d{4}-\d{2}(-\d{2})?$/.test(s)) return s;
  const isoMatch = s.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
  if (isoMatch) {
    return `${isoMatch[1]} ${isoMatch[2]} UTC`;
  }
  return s;
}

/**
 * Format ISO timestamp into a compact relative label for sidebar conversation history.
 */
export function formatRelativeTime(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso);

  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);

  if (diffMs >= 0 && diffMins < 1) return "Just now";
  if (diffMs >= 0 && diffMins < 60) return `${diffMins}m ago`;

  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfDate = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const dayDiff = Math.round((startOfToday.getTime() - startOfDate.getTime()) / 86400000);

  if (dayDiff === 0) return "Today";
  if (dayDiff === 1) return "Yesterday";
  if (dayDiff > 1 && dayDiff < 7) return `${dayDiff}d ago`;

  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
}

/**
 * Format ISO timestamp into a readable localized date/time string for tooltips and turn metadata.
 */
export function formatShortTimestamp(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return String(iso);
  }
}
