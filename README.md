# Daily Digest

A dark editorial **Personal News Aggregation & Research Dashboard** (Web V1) backed by a frontend-independent FastAPI + SQLite + RSS/Atom ingestion service designed for reuse by a future Android client.

---

## Features

- **Six Curated Categories:** Business & Economy, Finance & Investing, Technology & AI, India, World & Geopolitics, and Science & Research.
- **Verified RSS & Atom Engine:** Backend ingestion supporting RSS 2.0, RSS 1.0/RDF, and Atom with ETag / `Last-Modified` conditional requests, timeouts, safe redirect checking, and HTML sanitization.
- **Three-Stage Deduplication:** Deduplicates by feed GUID, canonical URL (stripping tracking query parameters), and normalized title fallback while preserving multi-feed attribution.
- **Feed Verification & Health Monitoring:** Every source is verified before activation (`active`, `error`, `unverified`, `disabled`) with HTTP status, format, article count, and diagnostic messages.
- **Persistent Saved Articles:** Bookmarked articles store a durable snapshot in SQLite so they remain readable even after leaving live feeds.
- **Full-Collection Search:** Search across headlines, descriptions, publishers, and categories with category filtering.
- **Configurable Refresh & Preferences:** Manual refresh (with concurrency lock and cooldown), APScheduler automatic polling (default 60 minutes), personalized greeting (`Welcome, {User}` + circular initial badge), and quick feed preferences.
- **Android-Ready Architecture:** All collection, parsing, deduplication, search, bookmarking, and settings live behind a REST API (`/api/*`) with OpenAPI documentation at `/docs`.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend (Web V1) | HTML5, CSS3, Modular Vanilla JavaScript (ES Modules) |
| Backend API | Python 3.12, FastAPI, Uvicorn |
| Database & ORM | SQLite, SQLAlchemy 2.x |
| Feed Parsing & HTTP | `feedparser`, `httpx`, `beautifulsoup4` |
| Scheduling | APScheduler (`BackgroundScheduler`) |
| Testing | `pytest`, FastAPI `TestClient` |

---

## Directory Structure

```text
Daily Digest 🗞️/
├── Assets/                     # Original design references & Sources.md (preserved)
├── Daily Digest 🗞️ Plan.png        # Original wireframe specification (preserved)
├── Opening Animation.mp4       # Original opening animation reference (preserved)
├── backend/
│   ├── app/
│   │   ├── api/routes.py       # REST API endpoints (/api/*)
│   │   ├── database/session.py # SQLite engine & session management
│   │   ├── models/models.py    # Category, Source, Article, ArticleSource, SavedArticle, AppSetting, RefreshRun
│   │   ├── schemas/schemas.py  # Pydantic DTOs
│   │   ├── services/
│   │   │   ├── deduplication.py
│   │   │   ├── feed_collector.py
│   │   │   ├── feed_parser.py
│   │   │   ├── scheduler.py
│   │   │   ├── security.py     # SSRF protection & HTML sanitization
│   │   │   └── seed_service.py
│   │   ├── config.py
│   │   └── main.py             # FastAPI app & static frontend mount
│   ├── scripts/
│   │   └── verify_feeds.py     # Batch verification & initial seed sync script
│   └── requirements.txt
├── data/
│   ├── sources.json            # Externalized curated source configuration
│   └── daily_digest.db         # Local SQLite database (auto-created, gitignored)
├── frontend/
│   ├── css/                    # base.css, layout.css, components.css, responsive.css
│   ├── js/                     # app.js, api.js, articles.js, bookmarks.js, sources.js, settings.js, utils.js
│   └── index.html
├── tests/                      # pytest backend & static UI checks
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

### 2. Environment configuration (optional)

Copy `.env.example` to `.env` if you want to customize ports, intervals, or database path:

```powershell
Copy-Item .env.example .env
```

### 3. Verify curated feeds & seed database (optional, already pre-verified in `data/sources.json`)

```powershell
.\.venv\Scripts\python.exe backend\scripts\verify_feeds.py
```

### 4. Start the backend and web dashboard

```powershell
.\.venv\Scripts\uvicorn.exe backend.app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000/** in your browser.  
Interactive OpenAPI documentation is available at **http://127.0.0.1:8000/docs**.

---

## Managing & Testing Sources

1. Open **Manage Sources** from the sidebar or top bar.
2. Click **Add Source**, fill in the publisher name, category, and RSS/Atom URL, and save.
   - New sources start as `unverified` and disabled.
   - Private/loopback URLs (e.g., `localhost`, `127.0.0.1`, `192.168.*`) are blocked for SSRF protection.
3. Click **Test Feed** on any source row to inspect HTTP status, content type, format, article count, and recent publication dates.
4. Click **Enable** to activate a verified feed and ingest its latest articles.

---

## API Reference Summary

- `GET /api/health` — Database and service health check
- `GET /api/categories` — List the 6 categories with article & active source counts
- `GET /api/articles` — Paginated article feed (`category_id`, `source_id`, `source_type`, `sort`, `limit`, `offset`)
- `GET /api/articles/search` — Full-collection search across title, description, publisher, and category
- `GET /api/articles/{id}` — Single article detail
- `GET /api/sources` / `POST /api/sources` / `PUT /api/sources/{id}` / `DELETE /api/sources/{id}`
- `POST /api/sources/{id}/test` — Run live RSS/Atom endpoint verification
- `POST /api/refresh` — Trigger manual refresh (concurrency-locked)
- `GET /api/bookmarks` / `POST /api/bookmarks` / `DELETE /api/bookmarks/{id}` / `DELETE /api/bookmarks/by-article/{article_id}`
- `GET /api/settings` / `PUT /api/settings` — Profile name, refresh interval, sorting, date format, link & excerpt preferences
- `GET /api/stats` — Source health & sync summary

---

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

---

## Troubleshooting & Known Limitations

- **Unconfirmed Institutional Sources:** Official regulators and research hubs without dependable public RSS feeds in `Assets/Sources.md` (such as RBI, SEBI, PIB, PRS Legislative Research, CFR, International Crisis Group, Nature, Quanta Magazine, and arXiv's general directory) remain marked `unverified` rather than substituting unofficial mirrors.
- **Blocked / Malformed Feeds:** Publishers returning `HTTP 403` (e.g., NBER, Business Standard) or invalid XML (e.g., The Indian Express print feed at verification time) are automatically flagged as `error` with diagnostic details without interrupting other feeds.
- **Paywalled Articles:** Sources like Financial Times provide headlines/excerpts where available and link directly to the publisher's site without bypassing paywalls.
- **Single-User V1:** Built as a personal local dashboard without multi-user auth; designed cleanly for single-user sync or token auth when adding the Android client.
