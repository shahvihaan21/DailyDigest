from pathlib import Path

from backend.app.services.feed_collector import HttpFetchResult
from backend.app.services.scheduler import _refresh_lock, run_refresh_cycle


MOCK_RSS_A = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Mock Tech</title>
    <item>
      <title>Quantum Processor Milestone Announced</title>
      <link>https://news.example.com/quantum?utm_source=feed</link>
      <guid>item-q1</guid>
      <pubDate>Mon, 28 Dec 2026 09:00:00 GMT</pubDate>
      <description>Engineers demonstrated lower error rates across a new superconducting processor architecture.</description>
    </item>
    <item>
      <title>Open Source Compiler Releases Major Update</title>
      <link>https://news.example.com/compiler</link>
      <guid>item-c2</guid>
      <pubDate>Mon, 28 Dec 2026 07:00:00 GMT</pubDate>
      <description>Faster incremental builds and reduced memory usage arrive in today's release.</description>
    </item>
  </channel>
</rss>
"""


def test_health_categories_settings_and_source_crud(client):
    test_client, _ = client

    health = test_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    cats = test_client.get("/api/categories")
    assert cats.status_code == 200
    assert len(cats.json()) == 2

    # Create source with blocked SSRF URL must fail 400
    bad_src = test_client.post(
        "/api/sources",
        json={
            "name": "Local Exploit",
            "category_id": "technology-ai",
            "feed_url": "http://127.0.0.1:9000/secret.xml",
        },
    )
    assert bad_src.status_code == 400

    # Create valid source (starts unverified & disabled)
    created = test_client.post(
        "/api/sources",
        json={
            "name": "Public Example Feed",
            "category_id": "business-economy",
            "homepage_url": "https://8.8.8.8/",
            "feed_url": "https://8.8.8.8/rss.xml",
        },
    )
    assert created.status_code == 201
    src_data = created.json()
    assert src_data["status"] == "unverified"
    assert src_data["enabled"] is False

    # Edit source
    edited = test_client.put(f"/api/sources/{src_data['id']}", json={"name": "Renamed Feed"})
    assert edited.status_code == 200
    assert edited.json()["name"] == "Renamed Feed"

    # Settings update
    updated_settings = test_client.put(
        "/api/settings",
        json={"user_name": "Vihaan", "refresh_interval_minutes": 45, "date_format": "both"},
    )
    assert updated_settings.status_code == 200
    assert updated_settings.json()["user_name"] == "Vihaan"
    assert updated_settings.json()["refresh_interval_minutes"] == 45

    # Delete source
    deleted = test_client.delete(f"/api/sources/{src_data['id']}")
    assert deleted.status_code == 204


def test_feed_verification_refresh_search_and_bookmark_persistence(client, monkeypatch):
    test_client, _ = client

    def fake_safe_fetch(url, **kwargs):
        if "broken.example.com" in url:
            return HttpFetchResult(
                ok=False,
                not_modified=False,
                status_code=503,
                content_type=None,
                final_url=url,
                redirected=False,
                etag=None,
                last_modified=None,
                body=b"",
                error="HTTP error 503",
            )
        return HttpFetchResult(
            ok=True,
            not_modified=False,
            status_code=200,
            content_type="application/rss+xml",
            final_url=url,
            redirected=False,
            etag='"v1"',
            last_modified=None,
            body=MOCK_RSS_A,
            error=None,
        )

    import backend.app.services.feed_collector as collector_mod

    monkeypatch.setattr(collector_mod, "safe_fetch_url", fake_safe_fetch)
    # Bypass DNS lookup on test fixture creation
    import backend.app.api.routes as routes_mod

    monkeypatch.setattr(routes_mod, "validate_outbound_url", lambda u, resolve_dns=True: u)

    # Test existing fixture source
    test_res = test_client.post("/api/sources/sample-tech/test")
    assert test_res.status_code == 200
    assert test_res.json()["ok"] is True
    assert test_res.json()["article_count"] == 2

    # Enable verified source
    enable_res = test_client.put("/api/sources/sample-tech", json={"enabled": True})
    assert enable_res.status_code == 200
    assert enable_res.json()["status"] == "active"

    # Add a failing source too — must not crash refresh of working source
    broken_created = test_client.post(
        "/api/sources",
        json={
            "name": "Broken Publisher",
            "category_id": "business-economy",
            "feed_url": "https://broken.example.com/feed.xml",
        },
    ).json()
    # Force-enable in DB via test failure check: enabling unverified failing feed returns 400
    bad_enable = test_client.put(f"/api/sources/{broken_created['id']}", json={"enabled": True})
    assert bad_enable.status_code == 400

    # Manual refresh collects 2 articles
    refresh_res = test_client.post("/api/refresh")
    assert refresh_res.status_code == 200
    assert refresh_res.json()["articles_added"] == 2

    # Verify articles sorted newest first & search works across title/description/publisher
    articles = test_client.get("/api/articles?sort=newest").json()
    assert articles["total"] == 2
    assert articles["items"][0]["title"] == "Quantum Processor Milestone Announced"

    search_hit = test_client.get("/api/articles/search?q=superconducting").json()
    assert search_hit["total"] == 1
    article_id = search_hit["items"][0]["id"]

    # Bookmark article
    bm_res = test_client.post("/api/bookmarks", json={"article_id": article_id})
    assert bm_res.status_code == 201
    bm_id = bm_res.json()["id"]

    # Delete source (and its live articles) -> saved article snapshot MUST remain preserved
    assert test_client.delete("/api/sources/sample-tech").status_code == 204
    saved_list = test_client.get("/api/bookmarks").json()
    assert len(saved_list) == 1
    assert saved_list[0]["id"] == bm_id
    assert saved_list[0]["title"] == "Quantum Processor Milestone Announced"

    # Clean up bookmark
    assert test_client.delete(f"/api/bookmarks/{bm_id}").status_code == 204
    assert test_client.get("/api/bookmarks").json() == []


def test_overlapping_refresh_prevented(test_db):
    _refresh_lock.acquire()
    try:
        res = run_refresh_cycle(trigger="manual")
        assert res.status == "already_running"
    finally:
        _refresh_lock.release()


def test_no_decorative_arrows_in_frontend():
    forbidden = ["→", "←", "↗", "↘", "›", "‹", "»", "«"]
    frontend_dir = Path(__file__).resolve().parents[1] / "frontend"
    for path in frontend_dir.rglob("*"):
        if path.is_file() and path.suffix in {".html", ".css", ".js"}:
            content = path.read_text(encoding="utf-8")
            for glyph in forbidden:
                assert glyph not in content, f"Forbidden arrow glyph {glyph!r} found in {path}"
