import { api } from "./api.js?v=7";
import { escapeHtml, formatArticleDate } from "./utils.js?v=7";

export async function renderSourcesView(container, state, callbacks) {
  container.innerHTML = `
    <header class="masthead">
      <div>
        <h1 class="editorial-heading masthead-title">Sources</h1>
        <p class="masthead-subtitle">Every publication listed here is verified. Enable or pause feeds, test endpoints, or add new ones.</p>
      </div>
      <div class="masthead-controls">
        <button type="button" class="btn btn-primary btn-sm" id="add-source-btn">Add source</button>
      </div>
    </header>

    <section class="summary-bar" id="sources-stats-strip">
      <div class="summary-metric"><span class="summary-metric-label">Verified</span><span class="summary-metric-value" id="stat-total">—</span></div>
      <div class="summary-metric"><span class="summary-metric-label">Active</span><span class="summary-metric-value" id="stat-active">—</span></div>
      <div class="summary-metric"><span class="summary-metric-label">Paused</span><span class="summary-metric-value" id="stat-disabled">—</span></div>
    </section>

    <section class="tab-strip">
      <button type="button" class="tab-link ${state.sourcesStatusFilter === "all" ? "active" : ""}" data-src-status="all">All</button>
      <button type="button" class="tab-link ${state.sourcesStatusFilter === "active" ? "active" : ""}" data-src-status="active">Active</button>
      <button type="button" class="tab-link ${state.sourcesStatusFilter === "disabled" ? "active" : ""}" data-src-status="disabled">Paused</button>
      <div style="margin-left:auto;">
        <select id="sources-cat-select" class="select-input select-input--quiet" aria-label="Filter sources by category">
          <option value="all">All sections</option>
          ${state.categories
            .map(
              (c) =>
                `<option value="${escapeHtml(c.id)}" ${state.sourcesCategoryFilter === c.id ? "selected" : ""}>${escapeHtml(c.name)}</option>`
            )
            .join("")}
        </select>
      </div>
    </section>

    <div id="sources-list-region">
      <div class="loading-state"><p>Loading sources...</p></div>
    </div>
  `;

  container.querySelector("#add-source-btn").addEventListener("click", () => {
    callbacks.onOpenSourceModal(null, () => renderSourcesView(container, state, callbacks));
  });

  container.querySelectorAll("[data-src-status]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.sourcesStatusFilter = btn.dataset.srcStatus;
      renderSourcesView(container, state, callbacks);
    });
  });

  const catSelect = container.querySelector("#sources-cat-select");
  catSelect.addEventListener("change", () => {
    state.sourcesCategoryFilter = catSelect.value;
    loadSources();
  });

  const region = container.querySelector("#sources-list-region");

  async function refreshStatsStrip() {
    try {
      const stats = await api.getStats();
      container.querySelector("#stat-total").textContent = String(stats.total_sources);
      container.querySelector("#stat-active").textContent = String(stats.active_sources);
      container.querySelector("#stat-disabled").textContent = String(stats.disabled_sources);
    } catch {
      // Non-blocking
    }
  }

  async function loadSources() {
    await refreshStatsStrip();
    try {
      const sources = await api.getSources({
        category_id: state.sourcesCategoryFilter !== "all" ? state.sourcesCategoryFilter : undefined,
        status: state.sourcesStatusFilter !== "all" ? state.sourcesStatusFilter : undefined,
      });

      if (!sources.length) {
        region.innerHTML = `
          <div class="empty-state">
            <h3>No sources match this filter</h3>
            <p>Change your section filter or add a new RSS or Atom feed.</p>
          </div>
        `;
        return;
      }

      region.innerHTML = `
        <div class="editorial-stream">
          ${sources
            .map((src) => {
              const statusClass = `status-${escapeHtml(src.status)}`;
              const statusLabel = src.status === "disabled" ? "paused" : src.status;
              const lastRefresh = src.last_successful_fetch_at
                ? formatArticleDate(src.last_successful_fetch_at, "relative")
                : "Not fetched yet";
              return `
                <div class="source-row" data-source-id="${escapeHtml(src.id)}">
                  <div class="source-row-main">
                    <div class="source-row-title-line">
                      <span class="source-row-name">${escapeHtml(src.name)}</span>
                      <span class="status-pill ${statusClass}">${escapeHtml(statusLabel)}</span>
                      <span class="story-category-label">${escapeHtml(src.category_name)}</span>
                    </div>
                    <div class="source-row-meta">
                      <span>${src.article_count} articles</span>
                      <span>Synced ${escapeHtml(lastRefresh)}</span>
                      <span>${escapeHtml((src.feed_type || "rss").toUpperCase())}</span>
                      ${src.country ? `<span>${escapeHtml(src.country)}</span>` : ""}
                    </div>
                    <div class="source-row-url">${escapeHtml(src.feed_url)}</div>
                    ${src.last_error ? `<div class="source-row-error">${escapeHtml(src.last_error)}</div>` : ""}
                    <div class="inline-feedback hidden" data-test-output="${escapeHtml(src.id)}" style="margin-top:8px;"></div>
                  </div>
                  <div class="source-row-actions">
                    <label class="toggle-switch" title="${src.enabled ? "Pause feed" : "Enable feed"}">
                      <input type="checkbox" data-toggle-source="${escapeHtml(src.id)}" ${src.enabled ? "checked" : ""} />
                      <span class="toggle-track"></span>
                    </label>
                    <button type="button" class="btn btn-outline btn-sm" data-test-source="${escapeHtml(src.id)}">Test</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-edit-source="${escapeHtml(src.id)}">Edit</button>
                    <button type="button" class="btn btn-danger btn-sm" data-delete-source="${escapeHtml(src.id)}">Delete</button>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `;

      region.querySelectorAll("[data-test-source]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.testSource;
          const out = region.querySelector(`[data-test-output="${CSS.escape(sid)}"]`);
          btn.disabled = true;
          btn.textContent = "Testing...";
          try {
            const res = await api.testSource(sid);
            out.classList.remove("hidden", "inline-feedback--ok");
            if (res.ok) {
              out.classList.add("inline-feedback--ok");
              out.textContent = `${res.diagnostic} HTTP ${res.http_status || 200}.`;
            } else {
              out.textContent = `Verification failed: ${res.diagnostic}`;
            }
            await refreshStatsStrip();
          } catch (err) {
            out.classList.remove("hidden", "inline-feedback--ok");
            out.textContent = err.message || "Feed test failed.";
          } finally {
            btn.disabled = false;
            btn.textContent = "Test";
          }
        });
      });

      region.querySelectorAll("[data-toggle-source]").forEach((input) => {
        input.addEventListener("change", async () => {
          const sid = input.dataset.toggleSource;
          const nextEnabled = input.checked;
          input.disabled = true;
          try {
            await api.updateSource(sid, { enabled: nextEnabled });
            if (nextEnabled) {
              callbacks.onBanner("Source enabled. Collecting latest stories...", "success");
              await api.triggerRefresh(sid);
            } else {
              callbacks.onBanner("Source paused.", "success");
            }
            await callbacks.onSourcesChanged();
            await loadSources();
          } catch (err) {
            input.checked = !nextEnabled;
            callbacks.onBanner(err.message || "Could not update source.", "error");
            input.disabled = false;
          }
        });
      });

      region.querySelectorAll("[data-edit-source]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const sid = btn.dataset.editSource;
          const target = sources.find((s) => s.id === sid);
          if (target) {
            callbacks.onOpenSourceModal(target, () => loadSources());
          }
        });
      });

      region.querySelectorAll("[data-delete-source]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const sid = btn.dataset.deleteSource;
          const target = sources.find((s) => s.id === sid);
          if (!target) return;
          if (!window.confirm(`Delete "${target.name}"? Saved articles remain preserved.`)) {
            return;
          }
          btn.disabled = true;
          try {
            await api.deleteSource(sid);
            callbacks.onBanner(`Deleted "${target.name}".`, "success");
            await callbacks.onSourcesChanged();
            await loadSources();
          } catch (err) {
            callbacks.onBanner(err.message || "Could not delete source.", "error");
            btn.disabled = false;
          }
        });
      });
    } catch (err) {
      region.innerHTML = `
        <div class="error-state">
          <h3>Could not load sources</h3>
          <p>${escapeHtml(err.message)}</p>
        </div>
      `;
    }
  }

  await loadSources();
}
