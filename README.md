# Daily Digest

A dark editorial **Personal News Aggregation & Research Dashboard** (Web V1) powered by a **Django + Django REST Framework + SQLite** backend and modular vanilla JavaScript frontend, designed for reuse by a future Android client.

---

## Features

- **Six Curated Categories:** Business & Economy, Finance & Investing, Technology & AI, India, World & Geopolitics, and Science & Research.
- **Verified RSS & Atom Engine:** Backend ingestion supporting RSS 2.0, RSS 1.0/RDF, and Atom with `ETag` / `Last-Modified` conditional requests (`304 Not Modified`), timeouts, SSRF protection, and HTML sanitization.
- **Three-Stage Deduplication:** Deduplicates by feed GUID, canonical URL (stripping tracking query parameters), and 48-hour normalized-title fallback while preserving multi-feed attribution.
- **Persistent Saved Articles:** Bookmarked articles store durable snapshots in SQLite (`saved_articles`) so they remain available even if sources are removed.
- **Automatic & Manual Refresh:** `APScheduler` periodic polling (default 60 minutes, configurable in Settings) plus concurrency-locked manual refresh.
- **Django Admin & Open REST API:** Built-in Django Admin (`/admin/`) and client-agnostic JSON API (`/api/*`) ready for a future Android app.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend (Web V1) | HTML5, CSS3, Modular Vanilla JavaScript (ES Modules) |
| Backend & API | Python 3.12, Django 5.2, Django REST Framework, Uvicorn (ASGI) |
| Database & ORM | SQLite, Django ORM (`django.db`) |
| Feed Parsing & HTTP | `feedparser`, `httpx`, `beautifulsoup4` |
| Scheduling | APScheduler (`BackgroundScheduler`) |
| Testing | `pytest`, DRF `APIClient` |

---

## Directory Structure

```text
DailyDigest/
├── Assets/                         # Original design references & Sources.md
├── DailyDigest Plan.png            # Original wireframe specification
├── Opening Animation.mp4           # Original opening animation reference
├── DailyDigest.ps1                 # Single-command ON/OFF/status controller
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── digest_project/             # Django project config (settings, urls, asgi, wsgi)
│   └── digest/                     # Core Django app
│       ├── admin.py
│       ├── apps.py
│       ├── middleware.py
│       ├── models.py               # Category, Source, Article, ArticleSource, SavedArticle, AppSetting, RefreshRun
│       ├── serializers.py
│       ├── urls.py
│       ├── views.py
│       ├── migrations/
│       ├── management/commands/verify_feeds.py
│       └── services/               # security, feed_parser, deduplication, feed_collector, seed_service, scheduler
├── data/
│   ├── sources.json                # Externalized curated source configuration
│   └── daily_digest.db             # Local SQLite database (auto-created, gitignored)
├── frontend/
│   ├── assets/                     # logo.png, opening-animation.mp4, favicon.svg
│   ├── css/                        # base.css, layout.css, components.css, responsive.css
│   ├── js/                         # app.js, api.js, articles.js, bookmarks.js, sources.js, settings.js, utils.js
│   └── index.html
├── tests/                          # pytest + DRF APIClient tests
├── .env.example
├── .gitignore
└── README.md
```

---

## Installation & Local Startup

### 1. Create and activate virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

### 2. Run Django migrations & verify feeds

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py verify_feeds
```

### 3. Start or stop the server

**Using the controller script:**

```powershell
.\DailyDigest.ps1 on      # Start silently in background
.\DailyDigest.ps1 off     # Stop server
.\DailyDigest.ps1 status  # Check status
```

**Or in foreground (development):**

```powershell
.\.venv\Scripts\uvicorn.exe digest_project.asgi:application --app-dir backend --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000/** in your browser.  
Django Admin is available at **http://127.0.0.1:8000/admin/**.

---

## API Reference Summary

- `GET /api/health` — Database and service health check
- `GET /api/categories` — List the 6 categories with article & active source counts
- `GET /api/articles` — Paginated article feed (`category_id`, `source_id`, `source_type`, `sort`, `limit`, `offset`)
- `GET /api/articles/search` — Full-collection search across title, description, publisher, and category
- `GET /api/articles/{id}` — Single article detail
- `GET /api/sources` / `POST /api/sources` / `PUT /api/sources/{id}` / `DELETE /api/sources/{id}`
- `POST /api/sources/{id}/test` — Live RSS/Atom endpoint verification
- `POST /api/refresh` — Trigger manual refresh (concurrency-locked)
- `GET /api/bookmarks` / `POST /api/bookmarks` / `DELETE /api/bookmarks/{id}` / `DELETE /api/bookmarks/by-article/{article_id}`
- `GET /api/settings` / `PUT /api/settings` — Profile name, refresh interval, sorting, date format, link & excerpt preferences
- `GET /api/stats` — Source health & sync summary

---

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```
