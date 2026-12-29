import { api } from "./api.js";
import {
  escapeHtml,
  formatArticleDate,
  getDisplayName,
  getPublisherMonogram,
  getSafeDomain,
  safeExternalUrl,
  saveIconSvg,
} from "./utils.js";

function renderPublisherBadge(publisherName, homepageUrl, originalUrl) {
  const domain = getSafeDomain(homepageUrl || originalUrl);
  const monogram = escapeHtml(getPublisherMonogram(publisherName));
  const safePub = escapeHtml(publisherName);
  const faviconHtml = domain
    ? `<img class="publisher-favicon" src="https://www.google.com/s2/favicons?domain=${encodeURIComponent(domain)}&sz=32" alt="" loading="lazy" onerror="this.style.display='none'; this.nextElementSibling.style.display='inline-flex';" /><span class="publisher-monogram" style="display:none">${monogram}</span>`
    : `<span class="publisher-monogram">${monogram}</span>`;

  return `
    <span class="publisher-chip">
      ${faviconHtml}
      <span class="publisher-name">${safePub}</span>
    </span>
  `;
}

export function renderArticleCard(article, settings, { isLead = false } = {}) {
  const targetAttr = settings.article_opening_behavior === "same_tab" ? "_self" : "_blank";
  const relAttr = targetAttr === "_blank" ? 'rel="noopener noreferrer"' : "";
  const safeUrl = escapeHtml(safeExternalUrl(article.original_url));
  const safeTitle = escapeHtml(article.title);
  const safeCat = escapeHtml(article.category_name || article.category_id);
  const dateLabel = escapeHtml(formatArticleDate(article.published_at || article.fetched_at, settings.date_format));

  const bodyText = settings.excerpt_style === "full" ? article.description : article.excerpt;
  const excerptHtml = bodyText ? `<p class="article-excerpt">${escapeHtml(bodyText)}</p>` : "";

  const alsoSeenHtml =
    Array.isArray(article.also_seen_in) && article.also_seen_in.length > 0
      ? `<div class="article-also-seen">Also carried by: ${escapeHtml(article.also_seen_in.join(", "))}</div>`
      : "";

  const sourceTypeBadge =
    article.source_type && article.source_type !== "editorial"
      ? `<span class="source-type-tag">${escapeHtml(article.source_type)}</span>`
      : "";

  const savedClass = article.is_saved ? "saved" : "";
  const savedLabel = article.is_saved ? "Saved" : "Save";

  return `
    <article class="article-card ${isLead ? "article-card--lead" : ""}" data-article-id="${article.id}">
      <div>
        <div class="article-meta-top">
          ${renderPublisherBadge(article.publisher_name, article.homepage_url, article.original_url)}
          <div class="meta-badges">
            ${sourceTypeBadge}
            <span class="category-tag">${safeCat}</span>
          </div>
        </div>
        <h3 class="article-headline" style="margin-top:10px;">
          <a href="${safeUrl}" target="${targetAttr}" ${relAttr}>${safeTitle}</a>
        </h3>
        ${excerptHtml ? `<div style="margin-top:8px;">${excerptHtml}</div>` : ""}
        ${alsoSeenHtml ? `<div style="margin-top:6px;">${alsoSeenHtml}</div>` : ""}
      </div>
      <div class="article-footer">
        <div class="article-footer-left">
          <span class="article-date">${dateLabel}</span>
          <a class="read-original-link" href="${safeUrl}" target="${targetAttr}" ${relAttr}>Read original article</a>
        </div>
        <button
          type="button"
          class="save-btn ${savedClass}"
          data-toggle-save="${article.id}"
          data-saved="${article.is_saved ? "1" : "0"}"
          aria-pressed="${article.is_saved ? "true" : "false"}"
        >
          ${saveIconSvg(article.is_saved)}
          <span>${savedLabel}</span>
        </button>
      </div>
    </article>
  `;
}

export async function renderFeedView(container, state, callbacks) {
  const isHome = state.currentView === "home";
  const activeCatId = isHome ? "all" : state.currentCategory;

  const activeCategoryObj = state.categories.find((c) => c.id === activeCatId);
  const headingText = isHome
    ? `Welcome, ${getDisplayName(state.settings.user_name)}`
    : activeCategoryObj?.name || "Category";

  const subtitleText = isHome
    ? "Today's curated briefing from your active publications."
    : activeCategoryObj?.description || "";

  container.innerHTML = `
    <section class="view-header">
      <div>
        <h1 class="editorial-heading view-title">${escapeHtml(headingText)}</h1>
        <p class="view-subtitle">${escapeHtml(subtitleText)}</p>
      </div>
      <div class="controls-right">
        <span class="muted-caption" id="feed-count-label">Loading...</span>
      </div>
    </section>

    <section class="controls-bar">
      <div class="filter-pills">
        <button type="button" class="pill-btn ${state.sourceTypeFilter === "all" ? "active" : ""}" data-type-filter="all">All</button>
        <button type="button" class="pill-btn ${state.sourceTypeFilter === "editorial" ? "active" : ""}" data-type-filter="editorial">Editorial</button>
        <button type="button" class="pill-btn ${state.sourceTypeFilter === "official" ? "active" : ""}" data-type-filter="official">Official</button>
        <button type="button" class="pill-btn ${state.sourceTypeFilter === "research" ? "active" : ""}" data-type-filter="research">Research</button>
      </div>

      <div class="controls-right">
        <select id="feed-sort-select" class="select-input select-input--sm" aria-label="Sort articles">
          <option value="newest" ${state.sortOrder === "newest" ? "selected" : ""}>Newest first</option>
          <option value="oldest" ${state.sortOrder === "oldest" ? "selected" : ""}>Oldest first</option>
        </select>
      </div>
    </section>

    <div id="feed-articles-region">
      <div class="loading-state"><p>Loading articles...</p></div>
    </div>
  `;

  container.querySelectorAll("[data-type-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.sourceTypeFilter = btn.dataset.typeFilter;
      state.feedOffset = 0;
      renderFeedView(container, state, callbacks);
    });
  });

  const sortSelect = container.querySelector("#feed-sort-select");
  if (sortSelect) {
    sortSelect.addEventListener("change", () => {
      state.sortOrder = sortSelect.value;
      state.feedOffset = 0;
      renderFeedView(container, state, callbacks);
    });
  }

  const region = container.querySelector("#feed-articles-region");
  const countLabel = container.querySelector("#feed-count-label");

  try {
    const data = await api.getArticles({
      category_id: activeCatId !== "all" ? activeCatId : undefined,
      source_type: state.sourceTypeFilter !== "all" ? state.sourceTypeFilter : undefined,
      sort: state.sortOrder,
      limit: state.feedLimit,
      offset: state.feedOffset,
    });

    countLabel.textContent = `${data.total} article${data.total === 1 ? "" : "s"}`;

    if (!data.items || data.items.length === 0) {
      region.innerHTML = `
        <div class="empty-state">
          <h3>No articles available</h3>
          <p>Refresh your active feeds or enable publications from Sources in your Profile menu.</p>
          <div class="modal-actions" style="justify-content:center;">
            <button type="button" class="btn btn-primary" id="empty-refresh-btn">Refresh Feeds</button>
            <button type="button" class="btn btn-secondary" id="empty-sources-btn">Open Sources</button>
          </div>
        </div>
      `;
      region.querySelector("#empty-refresh-btn").addEventListener("click", callbacks.onTriggerRefresh);
      region.querySelector("#empty-sources-btn").addEventListener("click", () => callbacks.onNavigate("sources"));
      return;
    }

    const cardsHtml = data.items
      .map((article, idx) => renderArticleCard(article, state.settings, { isLead: idx === 0 && state.feedOffset === 0 }))
      .join("");

    const hasPrev = state.feedOffset > 0;
    const hasNext = state.feedOffset + data.items.length < data.total;
    const paginationHtml =
      hasPrev || hasNext
        ? `<div class="controls-bar" style="margin-top:22px; margin-bottom:0;">
            <span class="muted-caption">Showing ${state.feedOffset + 1}–${state.feedOffset + data.items.length} of ${data.total}</span>
            <div class="controls-right">
              <button type="button" class="btn btn-secondary btn-sm" id="feed-prev-btn" ${hasPrev ? "" : "disabled"}>Previous</button>
              <button type="button" class="btn btn-secondary btn-sm" id="feed-next-btn" ${hasNext ? "" : "disabled"}>Next</button>
            </div>
          </div>`
        : "";

    region.innerHTML = `<div class="articles-stream">${cardsHtml}</div>${paginationHtml}`;

    region.querySelectorAll("[data-toggle-save]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const articleId = Number(btn.dataset.toggleSave);
        const currentlySaved = btn.dataset.saved === "1";
        btn.disabled = true;
        try {
          if (currentlySaved) {
            await api.deleteBookmarkByArticle(articleId);
            btn.dataset.saved = "0";
            btn.classList.remove("saved");
            btn.setAttribute("aria-pressed", "false");
            btn.innerHTML = `${saveIconSvg(false)}<span>Save</span>`;
          } else {
            await api.saveBookmark(articleId);
            btn.dataset.saved = "1";
            btn.classList.add("saved");
            btn.setAttribute("aria-pressed", "true");
            btn.innerHTML = `${saveIconSvg(true)}<span>Saved</span>`;
          }
          await callbacks.onBookmarkChanged();
        } catch (err) {
          callbacks.onBanner(err.message || "Could not update saved article.", "error");
        } finally {
          btn.disabled = false;
        }
      });
    });

    const prevBtn = region.querySelector("#feed-prev-btn");
    if (prevBtn) {
      prevBtn.addEventListener("click", () => {
        state.feedOffset = Math.max(0, state.feedOffset - state.feedLimit);
        renderFeedView(container, state, callbacks);
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    }

    const nextBtn = region.querySelector("#feed-next-btn");
    if (nextBtn) {
      nextBtn.addEventListener("click", () => {
        state.feedOffset += state.feedLimit;
        renderFeedView(container, state, callbacks);
        window.scrollTo({ top: 0, behavior: "smooth" });
      });
    }
  } catch (err) {
    countLabel.textContent = "Error";
    region.innerHTML = `
      <div class="error-state">
        <h3>Unable to load articles</h3>
        <p>${escapeHtml(err.message || "Backend request failed.")}</p>
        <button type="button" class="btn btn-secondary" id="retry-feed-btn">Retry</button>
      </div>
    `;
    region.querySelector("#retry-feed-btn").addEventListener("click", () => renderFeedView(container, state, callbacks));
  }
}
