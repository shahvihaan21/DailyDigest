export function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function getDisplayName(userName) {
  const cleaned = (userName || "").trim();
  return cleaned || "Reader";
}

export function getInitial(userName) {
  const name = getDisplayName(userName);
  return name.charAt(0).toUpperCase();
}

export function formatCurrentHeaderDate() {
  return new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date());
}

export function formatArticleDate(isoString, mode = "relative") {
  if (!isoString) return "Date unavailable";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "Date unavailable";

  const diffMs = Date.now() - date.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  let relativeStr = "";
  if (diffMins < 1) relativeStr = "Just now";
  else if (diffMins < 60) relativeStr = `${diffMins}m ago`;
  else if (diffMins < 1440) relativeStr = `${Math.floor(diffMins / 60)}h ago`;
  else {
    const days = Math.floor(diffMins / 1440);
    relativeStr = days === 1 ? "1d ago" : `${days}d ago`;
  }

  const absoluteStr = new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);

  if (mode === "absolute") return absoluteStr;
  if (mode === "both") return `${relativeStr} · ${absoluteStr}`;
  return relativeStr;
}

export function getPublisherMonogram(name) {
  const clean = (name || "D").trim();
  return clean.charAt(0).toUpperCase();
}

export function getSafeDomain(urlStr) {
  try {
    const parsed = new URL(urlStr);
    return parsed.hostname;
  } catch {
    return "";
  }
}

export function safeExternalUrl(urlStr) {
  try {
    const parsed = new URL(urlStr);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.href;
    }
    return "#";
  } catch {
    return "#";
  }
}

/**
 * Clean geometric diamond/bookmark icon matching Daily Digest 🗞️ Plan.png.
 * Contains zero decorative arrows.
 */
export function saveIconSvg(isSaved) {
  if (isSaved) {
    return `<svg viewBox="0 0 20 20" width="14" height="14" aria-hidden="true">
      <polygon points="10,2 18,10 10,18 2,10" fill="currentColor" stroke="currentColor" stroke-width="1.4" />
    </svg>`;
  }
  return `<svg viewBox="0 0 20 20" width="14" height="14" fill="none" aria-hidden="true">
    <polygon points="10,2 18,10 10,18 2,10" stroke="currentColor" stroke-width="1.5" />
  </svg>`;
}
