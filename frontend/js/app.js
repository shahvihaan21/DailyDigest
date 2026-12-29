import { api } from "./api.js?v=6";
import { renderFeedView } from "./articles.js?v=6";
import { renderSavedView } from "./bookmarks.js?v=6";
import { renderSettingsView } from "./settings.js?v=6";
import { renderSourcesView } from "./sources.js?v=6";
import { formatCurrentHeaderDate, getDisplayName, getInitial } from "./utils.js?v=6";

const state = {
  currentView: "home", // home | category | saved | sources | settings
  currentCategory: "all",
  sourceTypeFilter: "all",
  sortOrder: "newest",
  feedLimit: 30,
  feedOffset: 0,

  sourcesCategoryFilter: "all",
  sourcesStatusFilter: "all",

  categories: [],
  settings: {
    user_name: "",
    refresh_interval_minutes: 60,
    default_sort: "newest",
    date_format: "relative",
    default_category: "all",
    article_opening_behavior: "new_tab",
    excerpt_style: "concise",
  },
  stats: null,
};

const el = {
  splashOverlay: document.getElementById("splash-overlay"),
  splashVideo: document.getElementById("splash-video"),
  onboardingModal: document.getElementById("onboarding-modal"),
  onboardingForm: document.getElementById("onboarding-form"),
  onboardingNameInput: document.getElementById("onboarding-name-input"),
  onboardingSkipBtn: document.getElementById("onboarding-skip-btn"),
  sourceModal: document.getElementById("source-modal"),
  sourceModalTitle: document.getElementById("source-modal-title"),
  sourceModalClose: document.getElementById("source-modal-close"),
  sourceForm: document.getElementById("source-form"),
  sourceFormId: document.getElementById("source-form-id"),
  sourceName: document.getElementById("source-name"),
  sourceCategory: document.getElementById("source-category"),
  sourceFeedUrl: document.getElementById("source-feed-url"),
  sourceHomepageUrl: document.getElementById("source-homepage-url"),
  sourceType: document.getElementById("source-type"),
  sourceFeedType: document.getElementById("source-feed-type"),
  sourceLanguage: document.getElementById("source-language"),
  sourceCountry: document.getElementById("source-country"),
  sourceNotes: document.getElementById("source-notes"),
  sourceFormFeedback: document.getElementById("source-form-feedback"),
  sourceFormCancel: document.getElementById("source-form-cancel"),
  sourceFormSubmit: document.getElementById("source-form-submit"),

  sidebar: document.getElementById("sidebar"),
  sidebarBackdrop: document.getElementById("sidebar-backdrop"),
  mobileMenuBtn: document.getElementById("mobile-menu-btn"),
  brandHomeBtn: document.getElementById("brand-home-btn"),
  currentDateLabel: document.getElementById("current-date-label"),
  manualRefreshBtn: document.getElementById("manual-refresh-btn"),
  refreshDot: document.getElementById("refresh-dot"),
  refreshBtnLabel: document.getElementById("refresh-btn-label"),
  profileAvatarBtn: document.getElementById("profile-avatar-btn"),
  profileInitial: document.getElementById("profile-initial"),
  profilePanel: document.getElementById("profile-panel"),
  profilePanelName: document.getElementById("profile-panel-name"),
  panelSavedCount: document.getElementById("panel-saved-count"),
  navSavedCount: document.getElementById("nav-saved-count"),
  sidebarHealthSummary: document.getElementById("sidebar-health-summary"),
  statusBanner: document.getElementById("status-banner"),
  mainContent: document.getElementById("main-content"),
};

let bannerTimeout = null;
let onSourceModalDone = null;

function showBanner(message, type = "info") {
  clearTimeout(bannerTimeout);
  el.statusBanner.textContent = message;
  el.statusBanner.className = "status-banner";
  if (type === "error") el.statusBanner.classList.add("status-banner--error");
  if (type === "success") el.statusBanner.classList.add("status-banner--success");
  el.statusBanner.classList.remove("hidden");
  bannerTimeout = setTimeout(() => {
    el.statusBanner.classList.add("hidden");
  }, 5500);
}

function updateProfileChrome() {
  const displayName = getDisplayName(state.settings.user_name);
  const initial = getInitial(state.settings.user_name);
  el.profileInitial.textContent = initial;
  el.profilePanelName.textContent = displayName;
}

async function refreshStatsChrome() {
  try {
    const stats = await api.getStats();
    state.stats = stats;
    el.navSavedCount.textContent = String(stats.total_saved);
    el.panelSavedCount.textContent = String(stats.total_saved);

    const statusLabel = `${stats.active_sources} active feed${stats.active_sources === 1 ? "" : "s"}`;
    const syncText = stats.last_refresh_at
      ? `Last sync: ${new Date(stats.last_refresh_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`
      : "Ready to sync";

    el.sidebarHealthSummary.innerHTML = `
      <span class="status-pill status-active">${statusLabel}</span>
      <span class="muted-caption">${syncText}</span>
    `;
  } catch {
    // Non-blocking
  }
}

function updateActiveNav() {
  document.querySelectorAll(".sidebar-nav .nav-item").forEach((btn) => {
    const view = btn.dataset.view;
    const cat = btn.dataset.category;
    const isActive =
      (state.currentView === "category" && view === "category" && cat === state.currentCategory) ||
      (state.currentView !== "category" && view === state.currentView);
    btn.classList.toggle("active", isActive);
  });
}

function closeMobileSidebar() {
  el.sidebar.classList.remove("open");
  el.sidebarBackdrop.classList.add("hidden");
}

function navigateTo(view, categoryId = "all") {
  state.currentView = view;
  if (view === "category") {
    state.currentCategory = categoryId;
  }
  state.feedOffset = 0;
  closeMobileSidebar();
  el.profilePanel.classList.add("hidden");
  el.profileAvatarBtn.setAttribute("aria-expanded", "false");
  updateActiveNav();
  renderCurrentView();
}

const callbacks = {
  onNavigate: navigateTo,
  onBanner: showBanner,
  onTriggerRefresh: () => handleManualRefresh(),
  onBookmarkChanged: () => refreshStatsChrome(),
  onSourcesChanged: () => refreshStatsChrome(),
  onSettingsChanged: () => {
    updateProfileChrome();
    renderCurrentView();
  },
  onOpenSourceModal: (sourceObj, doneCb) => openSourceModal(sourceObj, doneCb),
};

async function renderCurrentView() {
  if (state.currentView === "home" || state.currentView === "category") {
    await renderFeedView(el.mainContent, state, callbacks);
  } else if (state.currentView === "saved") {
    await renderSavedView(el.mainContent, state, callbacks);
  } else if (state.currentView === "sources") {
    await renderSourcesView(el.mainContent, state, callbacks);
  } else if (state.currentView === "settings") {
    await renderSettingsView(el.mainContent, state, callbacks);
  }
}

async function handleManualRefresh() {
  el.manualRefreshBtn.disabled = true;
  el.refreshDot.classList.add("syncing");
  el.refreshBtnLabel.textContent = "Refreshing...";
  try {
    const res = await api.triggerRefresh();
    if (res.status === "already_running") {
      showBanner(res.summary, "info");
    } else if (res.errors_count > 0) {
      showBanner(res.summary, "error");
    } else {
      showBanner(res.summary, "success");
    }
    await refreshStatsChrome();
    await renderCurrentView();
  } catch (err) {
    showBanner(err.message || "Feed refresh failed.", "error");
  } finally {
    el.manualRefreshBtn.disabled = false;
    el.refreshDot.classList.remove("syncing");
    el.refreshBtnLabel.textContent = "Refresh";
  }
}

function openSourceModal(sourceObj = null, doneCb = null) {
  onSourceModalDone = doneCb;
  el.sourceFormFeedback.classList.add("hidden");
  el.sourceFormFeedback.textContent = "";

  el.sourceCategory.innerHTML = state.categories
    .map((c) => `<option value="${c.id}">${c.name}</option>`)
    .join("");

  if (sourceObj) {
    el.sourceModalTitle.textContent = `Edit Source — ${sourceObj.name}`;
    el.sourceFormId.value = sourceObj.id;
    el.sourceName.value = sourceObj.name;
    el.sourceCategory.value = sourceObj.category_id;
    el.sourceFeedUrl.value = sourceObj.feed_url || "";
    el.sourceHomepageUrl.value = sourceObj.homepage_url || "";
    el.sourceType.value = sourceObj.source_type || "editorial";
    el.sourceFeedType.value = sourceObj.feed_type || "rss";
    el.sourceLanguage.value = sourceObj.language || "en";
    el.sourceCountry.value = sourceObj.country || "";
    el.sourceNotes.value = sourceObj.notes || "";
  } else {
    el.sourceModalTitle.textContent = "Add News Source";
    el.sourceFormId.value = "";
    el.sourceForm.reset();
    el.sourceLanguage.value = "en";
  }

  el.sourceModal.classList.remove("hidden");
}

function closeSourceModal() {
  el.sourceModal.classList.add("hidden");
}

function playSplashIfNeeded() {
  if (!el.splashOverlay) return;
  el.splashOverlay.classList.remove("hidden", "fade-out");

  let dismissed = false;
  let fallbackTimer = null;

  const dismiss = () => {
    if (dismissed) return;
    dismissed = true;
    clearTimeout(fallbackTimer);
    try {
      if (el.splashVideo) {
        el.splashVideo.pause();
      }
    } catch {
      // Ignore media pause issues
    }
    el.splashOverlay.classList.add("fade-out");
    setTimeout(() => {
      el.splashOverlay.classList.add("hidden");
    }, 320);
  };

  // Hard cap at 2.2s so the splash never blocks the dashboard
  fallbackTimer = setTimeout(dismiss, 2200);

  if (el.splashVideo) {
    try {
      el.splashVideo.currentTime = 0;
    } catch {
      // Ignore before metadata loads
    }
    el.splashVideo.addEventListener("ended", dismiss, { once: true });
    el.splashVideo.addEventListener("error", dismiss, { once: true });
    try {
      const playPromise = el.splashVideo.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(() => {
          // Autoplay blocked; fallback timer dismisses cleanly
        });
      }
    } catch {
      // Ignore play error
    }
  }

  el.splashOverlay.addEventListener("click", dismiss, { once: true });
}

function wireEvents() {
  document.querySelectorAll(".sidebar-nav .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const view = btn.dataset.view;
      const cat = btn.dataset.category || "all";
      navigateTo(view, cat);
    });
  });

  el.brandHomeBtn.addEventListener("click", () => navigateTo("home"));

  el.mobileMenuBtn.addEventListener("click", () => {
    el.sidebar.classList.toggle("open");
    el.sidebarBackdrop.classList.toggle("hidden");
  });
  el.sidebarBackdrop.addEventListener("click", closeMobileSidebar);

  el.manualRefreshBtn.addEventListener("click", handleManualRefresh);

  el.profileAvatarBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const isHidden = el.profilePanel.classList.toggle("hidden");
    el.profileAvatarBtn.setAttribute("aria-expanded", String(!isHidden));
  });

  document.addEventListener("click", (e) => {
    if (!el.profilePanel.classList.contains("hidden") && !e.target.closest(".profile-menu-wrapper")) {
      el.profilePanel.classList.add("hidden");
      el.profileAvatarBtn.setAttribute("aria-expanded", "false");
    }
  });

  el.profilePanel.querySelectorAll("[data-panel-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.panelAction;
      if (action === "profile") {
        navigateTo("settings");
        setTimeout(() => document.getElementById("setting-user-name")?.focus(), 80);
      } else if (action === "saved") {
        navigateTo("saved");
      } else if (action === "sources") {
        navigateTo("sources");
      } else if (action === "settings") {
        navigateTo("settings");
      }
    });
  });

  el.onboardingForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = el.onboardingNameInput.value.trim() || "Reader";
    try {
      state.settings = await api.updateSettings({ user_name: name });
      updateProfileChrome();
      el.onboardingModal.classList.add("hidden");
      renderCurrentView();
    } catch (err) {
      showBanner(err.message || "Could not save profile name.", "error");
    }
  });

  el.onboardingSkipBtn.addEventListener("click", async () => {
    try {
      state.settings = await api.updateSettings({ user_name: "Reader" });
      updateProfileChrome();
    } catch {
      // ignore
    }
    el.onboardingModal.classList.add("hidden");
    renderCurrentView();
  });

  el.sourceModalClose.addEventListener("click", closeSourceModal);
  el.sourceFormCancel.addEventListener("click", closeSourceModal);
  el.sourceForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    el.sourceFormFeedback.classList.add("hidden");
    el.sourceFormFeedback.textContent = "";
    el.sourceFormSubmit.disabled = true;

    const existingId = el.sourceFormId.value;
    const payload = {
      name: el.sourceName.value.trim(),
      category_id: el.sourceCategory.value,
      feed_url: el.sourceFeedUrl.value.trim(),
      homepage_url: el.sourceHomepageUrl.value.trim(),
      source_type: el.sourceType.value,
      feed_type: el.sourceFeedType.value,
      language: el.sourceLanguage.value.trim() || "en",
      country: el.sourceCountry.value.trim().toUpperCase(),
      notes: el.sourceNotes.value.trim(),
    };

    try {
      if (existingId) {
        await api.updateSource(existingId, payload);
        showBanner(`Updated source "${payload.name}".`, "success");
      } else {
        await api.createSource(payload);
        showBanner(`Added source "${payload.name}". Use "Test" before enabling it.`, "success");
      }
      closeSourceModal();
      await refreshStatsChrome();
      if (onSourceModalDone) await onSourceModalDone();
    } catch (err) {
      el.sourceFormFeedback.textContent = err.message || "Could not save source.";
      el.sourceFormFeedback.classList.remove("hidden");
    } finally {
      el.sourceFormSubmit.disabled = false;
    }
  });
}

async function init() {
  el.currentDateLabel.textContent = formatCurrentHeaderDate();
  playSplashIfNeeded();
  wireEvents();

  try {
    const [categories, settings] = await Promise.all([api.getCategories(), api.getSettings()]);
    state.categories = categories;
    state.settings = settings;
    state.sortOrder = settings.default_sort || "newest";
    if (settings.default_category && settings.default_category !== "all") {
      state.currentView = "category";
      state.currentCategory = settings.default_category;
    }

    updateProfileChrome();
    updateActiveNav();
    await refreshStatsChrome();

    if (!settings.user_name || !settings.user_name.trim()) {
      el.onboardingModal.classList.remove("hidden");
    }

    await renderCurrentView();
  } catch (err) {
    el.mainContent.innerHTML = `
      <div class="error-state">
        <h3>Unable to connect to Daily Digest backend</h3>
        <p>${err.message || "Ensure the FastAPI server is running."}</p>
      </div>
    `;
  }
}

init();
