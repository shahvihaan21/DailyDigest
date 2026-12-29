import { api } from "./api.js";
import {
  escapeHtml,
  formatArticleDate,
  getPublisherMonogram,
  safeExternalUrl,
  saveIconSvg,
} from "./utils.js";

export async function renderSavedView(container, state, callbacks) {
  container.innerHTML = `
    <section class="view-header">
      <div>
        <h1 class="editorial-heading view-title">Saved Articles</h1>
        <p class="view-subtitle">Bookmarked articles remain preserved here even after leaving live publisher feeds.</p>
      </div>
      <div class="controls-right">
        <span class="muted-caption" id="saved-count-label">Loading...</span>
      </div>
    </section>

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
            <p>Use the Save button on any article card to preserve it for later reading.</p>
            <button type="button" class="btn btn-secondary" id="saved-go-home">Browse Digest</button>
          </div>
        `;
        region.querySelector("#saved-go-home").addEventListener("click", () => callbacks.onNavigate("home"));
        return;
      }

      const targetAttr = state.settings.article_opening_behavior === "same_tab" ? "_self" : "_blank";
      const relAttr = targetAttr === "_blank" ? 'rel="noopener noreferrer"' : "";

      region.innerHTML = `
        <div class="articles-stream">
          ${items
            .map((item) => {
              const safeUrl = escapeHtml(safeExternalUrl(item.original_url));
              const bodyText = state.settings.excerpt_style === "full" ? item.description : item.excerpt;
              const pubDate = formatArticleDate(item.published_at || item.saved_at, state.settings.date_format);
              return `
                <article class="article-card" data-bookmark-id="${item.id}">
                  <div>
                    <div class="article-meta-top">
                      <span class="publisher-chip">
                        <span class="publisher-monogram">${escapeHtml(getPublisherMonogram(item.publisher_name))}</span>
                        <span class="publisher-name">${escapeHtml(item.publisher_name)}</span>
                      </span>
                      <span class="category-tag">${escapeHtml(item.category_name)}</span>
                    </div>
                    <h3 class="article-headline" style="margin-top:10px;">
                      <a href="${safeUrl}" target="${targetAttr}" ${relAttr}>${escapeHtml(item.title)}</a>
                    </h3>
                    ${bodyText ? `<p class="article-excerpt" style="margin-top:8px;">${escapeHtml(bodyText)}</p>` : ""}
                  </div>
                  <div class="article-footer">
                    <div class="article-footer-left">
                      <span class="article-date">${escapeHtml(pubDate)}</span>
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
            callbacks.onBanner(err.message || "Failed to remove saved article.", "error");
            btn.disabled = false;
          }
        });
      });
    } catch (err) {
      countLabel.textContent = "Error";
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
