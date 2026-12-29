const API_BASE = "/api";

async function request(path, options = {}) {
  const config = {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  };

  const response = await fetch(`${API_BASE}${path}`, config);
  if (response.status === 204) {
    return null;
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  } else {
    data = await response.text();
  }

  if (!response.ok) {
    const message = (data && data.detail) || (typeof data === "string" && data) || `Request failed (${response.status})`;
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  return data;
}

export const api = {
  getHealth: () => request("/health"),
  getCategories: () => request("/categories"),
  getStats: () => request("/stats"),

  getArticles: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/articles?${qs.toString()}`);
  },

  searchArticles: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/articles/search?${qs.toString()}`);
  },

  getSources: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/sources?${qs.toString()}`);
  },

  createSource: (payload) =>
    request("/sources", { method: "POST", body: JSON.stringify(payload) }),

  updateSource: (sourceId, payload) =>
    request(`/sources/${encodeURIComponent(sourceId)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteSource: (sourceId) =>
    request(`/sources/${encodeURIComponent(sourceId)}`, { method: "DELETE" }),

  testSource: (sourceId) =>
    request(`/sources/${encodeURIComponent(sourceId)}/test`, { method: "POST" }),

  triggerRefresh: (sourceId = null) => {
    const qs = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
    return request(`/refresh${qs}`, { method: "POST" });
  },

  getSettings: () => request("/settings"),

  updateSettings: (payload) =>
    request("/settings", { method: "PUT", body: JSON.stringify(payload) }),

  getBookmarks: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    return request(`/bookmarks?${qs.toString()}`);
  },

  saveBookmark: (articleId) =>
    request("/bookmarks", {
      method: "POST",
      body: JSON.stringify({ article_id: articleId }),
    }),

  deleteBookmark: (bookmarkId) =>
    request(`/bookmarks/${bookmarkId}`, { method: "DELETE" }),

  deleteBookmarkByArticle: (articleId) =>
    request(`/bookmarks/by-article/${articleId}`, { method: "DELETE" }),
};
