import { api } from "./api.js?v=7";
import { escapeHtml } from "./utils.js?v=7";

export async function renderSettingsView(container, state, callbacks) {
  const s = state.settings;
  let sources = [];
  try {
    sources = await api.getSources();
  } catch {
    sources = [];
  }

  const grouped = state.categories.map((cat) => ({
    category: cat,
    items: sources.filter((src) => src.category_id === cat.id),
  }));

  container.innerHTML = `
    <header class="masthead">
      <div>
        <h1 class="editorial-heading masthead-title">Settings</h1>
        <p class="masthead-subtitle">Manage your profile, reading preferences, refresh cadence, and active publications.</p>
      </div>
    </header>

    <div class="settings-sections">
      <section class="settings-block" id="settings-profile-section">
        <h2 class="settings-block-title">Profile</h2>
        <p class="settings-block-desc">Sets your welcome greeting and circular profile initial.</p>
        <form id="profile-settings-form" class="stack-form" style="max-width:420px;">
          <div class="form-group">
            <label class="field-label" for="setting-user-name">Display name</label>
            <input id="setting-user-name" type="text" class="text-input" maxlength="80" value="${escapeHtml(s.user_name)}" placeholder="e.g. Vihaan" />
          </div>
          <div class="modal-actions" style="justify-content:flex-start;">
            <button type="submit" class="btn btn-primary btn-sm">Update profile</button>
          </div>
        </form>
      </section>

      <section class="settings-block" id="settings-general-section">
        <h2 class="settings-block-title">Reading and refresh</h2>
        <p class="settings-block-desc">Configure automatic polling, default sorting, date display, and link behaviour.</p>
        <form id="general-settings-form" class="stack-form">
          <div class="form-grid">
            <div class="form-group">
              <label class="field-label" for="setting-refresh-interval">Auto refresh (minutes)</label>
              <input id="setting-refresh-interval" type="number" min="10" max="1440" class="text-input" value="${s.refresh_interval_minutes}" />
            </div>
            <div class="form-group">
              <label class="field-label" for="setting-default-sort">Default sorting</label>
              <select id="setting-default-sort" class="select-input">
                <option value="newest" ${s.default_sort === "newest" ? "selected" : ""}>Newest first</option>
                <option value="oldest" ${s.default_sort === "oldest" ? "selected" : ""}>Oldest first</option>
              </select>
            </div>
          </div>

          <div class="form-grid">
            <div class="form-group">
              <label class="field-label" for="setting-date-format">Date format</label>
              <select id="setting-date-format" class="select-input">
                <option value="relative" ${s.date_format === "relative" ? "selected" : ""}>Relative (e.g. 2h ago)</option>
                <option value="absolute" ${s.date_format === "absolute" ? "selected" : ""}>Date and time</option>
                <option value="both" ${s.date_format === "both" ? "selected" : ""}>Relative and date</option>
              </select>
            </div>
            <div class="form-group">
              <label class="field-label" for="setting-default-category">Starting section</label>
              <select id="setting-default-category" class="select-input">
                <option value="all" ${s.default_category === "all" ? "selected" : ""}>Home</option>
                ${state.categories
                  .map(
                    (c) =>
                      `<option value="${escapeHtml(c.id)}" ${s.default_category === c.id ? "selected" : ""}>${escapeHtml(c.name)}</option>`
                  )
                  .join("")}
              </select>
            </div>
          </div>

          <div class="form-grid">
            <div class="form-group">
              <label class="field-label" for="setting-open-behavior">Open articles in</label>
              <select id="setting-open-behavior" class="select-input">
                <option value="new_tab" ${s.article_opening_behavior === "new_tab" ? "selected" : ""}>New tab</option>
                <option value="same_tab" ${s.article_opening_behavior === "same_tab" ? "selected" : ""}>Same tab</option>
              </select>
            </div>
            <div class="form-group">
              <label class="field-label" for="setting-excerpt-style">Article summary</label>
              <select id="setting-excerpt-style" class="select-input">
                <option value="concise" ${s.excerpt_style === "concise" ? "selected" : ""}>First 15 words</option>
                <option value="full" ${s.excerpt_style === "full" ? "selected" : ""}>Full feed summary</option>
              </select>
            </div>
          </div>

          <div class="modal-actions" style="justify-content:flex-start;">
            <button type="submit" class="btn btn-primary btn-sm">Save changes</button>
          </div>
        </form>
      </section>

      <section class="settings-block" id="settings-preferences-section">
        <div class="modal-header" style="margin-bottom:4px;">
          <div>
            <h2 class="settings-block-title">Preferences</h2>
            <p class="settings-block-desc" style="margin-bottom:0;">Choose which verified publications appear in your digest.</p>
          </div>
          <button type="button" class="btn btn-outline btn-sm" id="prefs-open-sources-btn">Manage sources</button>
        </div>

        ${grouped
          .filter((g) => g.items.length > 0)
          .map(
            (g) => `
              <div class="pref-category-group">
                <h3 class="pref-category-heading">${escapeHtml(g.category.name)}</h3>
                <div class="pref-source-grid">
                  ${g.items
                    .map(
                      (src) => `
                        <div class="pref-source-item">
                          <div class="pref-source-info">
                            <span class="pref-source-name">${escapeHtml(src.name)}</span>
                            <span class="pref-source-cat">${escapeHtml((src.feed_type || "rss").toUpperCase())}${src.country ? ` ${escapeHtml(src.country)}` : ""}</span>
                          </div>
                          <label class="toggle-switch" title="${src.enabled ? "Pause publication" : "Enable publication"}">
                            <input type="checkbox" data-pref-toggle="${escapeHtml(src.id)}" ${src.enabled ? "checked" : ""} />
                            <span class="toggle-track"></span>
                          </label>
                        </div>
                      `
                    )
                    .join("")}
                </div>
              </div>
            `
          )
          .join("")}
      </section>
    </div>
  `;

  container.querySelector("#profile-settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const userName = container.querySelector("#setting-user-name").value.trim();
    try {
      const updated = await api.updateSettings({ user_name: userName });
      state.settings = updated;
      callbacks.onSettingsChanged();
      callbacks.onBanner("Profile updated.", "success");
    } catch (err) {
      callbacks.onBanner(err.message || "Could not update profile.", "error");
    }
  });

  container.querySelector("#general-settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      refresh_interval_minutes: Number(container.querySelector("#setting-refresh-interval").value),
      default_sort: container.querySelector("#setting-default-sort").value,
      date_format: container.querySelector("#setting-date-format").value,
      default_category: container.querySelector("#setting-default-category").value,
      article_opening_behavior: container.querySelector("#setting-open-behavior").value,
      excerpt_style: container.querySelector("#setting-excerpt-style").value,
    };
    try {
      const updated = await api.updateSettings(payload);
      state.settings = updated;
      state.sortOrder = updated.default_sort;
      callbacks.onSettingsChanged();
      callbacks.onBanner("Settings saved.", "success");
    } catch (err) {
      callbacks.onBanner(err.message || "Could not save settings.", "error");
    }
  });

  container.querySelector("#prefs-open-sources-btn").addEventListener("click", () => {
    callbacks.onNavigate("sources");
  });

  container.querySelectorAll("[data-pref-toggle]").forEach((input) => {
    input.addEventListener("change", async () => {
      const sid = input.dataset.prefToggle;
      const nextEnabled = input.checked;
      input.disabled = true;
      try {
        await api.updateSource(sid, { enabled: nextEnabled });
        if (nextEnabled) {
          await api.triggerRefresh(sid);
        }
        await callbacks.onSourcesChanged();
        input.disabled = false;
      } catch (err) {
        input.checked = !nextEnabled;
        callbacks.onBanner(err.message || "Could not update preference.", "error");
        input.disabled = false;
      }
    });
  });
}
