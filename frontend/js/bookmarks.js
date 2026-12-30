import { api } from "./api.js?v=7";
import {
  escapeHtml,
  formatArticleDate,
  getPublisherMonogram,
  safeExternalUrl,
  saveIconSvg,
} from "./utils.js?v=7";

export async function renderSavedView(container, state, callbacks) {
  container.innerHTML = `
    <header class="masthead">
      <div>
        <h1 class="editorial-heading masthead-title">Saved Articles</h1>
        <p class="masthead-subtitle">Stories you saved remain preserved here even after leaving live feeds.</p>
      </div>
      <div class="masthead-controls">
        <span class="muted-caption" id="saved-count-label"></span>
      </div>
    </header>

    <div id="saved-list-region">
      <div class="loading-state"><p>Loading saved articles...</p></div>
    </div>
  `;

  const region = container.querySelector("#saved-list-region");
  const countLabel = container.querySelector("#saved-count-label");

  async function loadSavedItems() {
    try {
      const items = await api.getBookmarks();
      countLabel.textContent = `${items.length} saved`;

      if (!items.length) {
        region.innerHTML = `
          <div class="empty-state">
            <h3>No saved articles yet</h3>
            <p>Select Save on any story in your briefing to keep it here for later reading.</p>
            <button type="button" class="btn btn-secondary" id="saved-go-home">Return to Home</button>
          </div>
        `;
        region.querySelector("#saved-go-home").addEventListener("click", () => callbacks.onNavigate("home"));
        return;
      }

      const targetAttr = state.settings.article_opening_behavior === "same_tab" ? "_self" : "_blank";
      const relAttr = targetAttr === "_blank" ? 'rel="noopener noreferrer"' : "";

      region.innerHTML = `
        <div class="editorial-stream">
          ${items
            .map((item) => {
              const safeUrl = escapeHtml(safeExternalUrl(item.original_url));
              const bodyText = state.settings.excerpt_style === "full" ? item.description : item.excerpt;
              const pubDate = formatArticleDate(item.published_at || item.saved_at, state.settings.date_format);
              return `
                <article class="story-row" data-bookmark-id="${item.id}">
                  <div class="story-meta">
                    <span class="publisher-chip">
                      <span class="publisher-monogram">${escapeHtml(getPublisherMonogram(item.publisher_name))}</span>
                      <span class="publisher-name">${escapeHtml(item.publisher_name)}</span>
                    </span>
                    <span class="story-category-label">${escapeHtml(item.category_name)}</span>
                  </div>
                  <h2 class="story-headline">
                    <a href="${safeUrl}" target="${targetAttr}" ${relAttr}>${escapeHtml(item.title)}</a>
                  </h2>
                  ${bodyText ? `<p class="story-excerpt">${escapeHtml(bodyText)}</p>` : ""}
                  <div class="story-footer">
                    <div class="story-footer-left">
                      <span class="story-date">${escapeHtml(pubDate)}</span>
                      <a class="read-original-link" href="${safeUrl}" target="${targetAttr}" ${relAttr}>Read original article</a>
                    </div>
                    <button type="button" class="save-btn saved" data-remove-bookmark="${item.id}">
                      ${saveIconSvg(true)}
                      <span>Remove</span>
                    </button>
                  </div>
                </article>
              `;
            })
            .join("")}
        </div>
      `;

      region.querySelectorAll("[data-remove-bookmark]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = Number(btn.dataset.removeBookmark);
          btn.disabled = true;
          try {
            await api.deleteBookmark(id);
            await callbacks.onBookmarkChanged();
            await loadSavedItems();
          } catch (err) {
            callbacks.onBanner(err.message || "Could not remove saved article.", "error");
            btn.disabled = false;
          }
        });
      });
    } catch (err) {
      countLabel.textContent = "";
      region.innerHTML = `
        <div class="error-state">
          <h3>Could not load saved articles</h3>
          <p>${escapeHtml(err.message)}</p>
        </div>
      `;
    }
  }

  await loadSavedItems();
}
