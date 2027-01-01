from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urljoin

import httpx
from django.conf import settings
from django.db import transaction

from digest.models import Article, ArticleSource, Source
from digest.services.deduplication import find_existing_article
from digest.services.feed_parser import ParsedFeedResult, parse_feed_bytes
from digest.services.security import UnsafeURLError, validate_outbound_url


MAX_REDIRECTS = 5
MAX_FEED_BYTES = 5 * 1024 * 1024


@dataclass
class HttpFetchResult:
    ok: bool
    not_modified: bool
    status_code: int | None
    content_type: str | None
    final_url: str
    redirected: bool
    etag: str | None
    last_modified: str | None
    body: bytes
    error: str | None = None


def safe_fetch_url(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout_seconds: int | None = None,
) -> HttpFetchResult:
    """Fetch a feed URL safely with SSRF checks on the initial URL and every redirect hop."""
    timeout = timeout_seconds or settings.FEED_REQUEST_TIMEOUT_SECONDS

    try:
        current_url = validate_outbound_url(url, resolve_dns=True)
    except UnsafeURLError as exc:
        return HttpFetchResult(
            ok=False,
            not_modified=False,
            status_code=None,
            content_type=None,
            final_url=url,
            redirected=False,
            etag=None,
            last_modified=None,
            body=b"",
            error=str(exc),
        )

    headers = {
        "User-Agent": settings.FEED_USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.1",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    redirected = False
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            for _ in range(MAX_REDIRECTS + 1):
                response = client.get(current_url, headers=headers)

                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        return HttpFetchResult(
                            ok=False,
                            not_modified=False,
                            status_code=response.status_code,
                            content_type=response.headers.get("content-type"),
                            final_url=current_url,
                            redirected=redirected,
                            etag=None,
                            last_modified=None,
                            body=b"",
                            error=f"HTTP {response.status_code} redirect missing Location header.",
                        )
                    next_url = urljoin(current_url, location)
                    try:
                        current_url = validate_outbound_url(next_url, resolve_dns=True)
                    except UnsafeURLError as exc:
                        return HttpFetchResult(
                            ok=False,
                            not_modified=False,
                            status_code=response.status_code,
                            content_type=None,
                            final_url=next_url,
                            redirected=True,
                            etag=None,
                            last_modified=None,
                            body=b"",
                            error=f"Unsafe redirect blocked: {exc}",
                        )
                    redirected = True
                    headers.pop("If-None-Match", None)
                    headers.pop("If-Modified-Since", None)
                    continue

                if response.status_code == 304:
                    return HttpFetchResult(
                        ok=True,
                        not_modified=True,
                        status_code=304,
                        content_type=response.headers.get("content-type"),
                        final_url=current_url,
                        redirected=redirected,
                        etag=response.headers.get("etag") or etag,
                        last_modified=response.headers.get("last-modified") or last_modified,
                        body=b"",
                        error=None,
                    )

                if response.status_code >= 400:
                    return HttpFetchResult(
                        ok=False,
                        not_modified=False,
                        status_code=response.status_code,
                        content_type=response.headers.get("content-type"),
                        final_url=current_url,
                        redirected=redirected,
                        etag=None,
                        last_modified=None,
                        body=b"",
                        error=f"HTTP error {response.status_code}",
                    )

                body = response.content[:MAX_FEED_BYTES]
                return HttpFetchResult(
                    ok=True,
                    not_modified=False,
                    status_code=response.status_code,
                    content_type=response.headers.get("content-type"),
                    final_url=current_url,
                    redirected=redirected,
                    etag=response.headers.get("etag"),
                    last_modified=response.headers.get("last-modified"),
                    body=body,
                    error=None,
                )

            return HttpFetchResult(
                ok=False,
                not_modified=False,
                status_code=None,
                content_type=None,
                final_url=current_url,
                redirected=True,
                etag=None,
                last_modified=None,
                body=b"",
                error="Exceeded maximum redirect hops.",
            )
    except httpx.TimeoutException:
        return HttpFetchResult(
            ok=False,
            not_modified=False,
            status_code=None,
            content_type=None,
            final_url=current_url,
            redirected=redirected,
            etag=None,
            last_modified=None,
            body=b"",
            error=f"Request timed out after {timeout}s.",
        )
    except httpx.HTTPError as exc:
        return HttpFetchResult(
            ok=False,
            not_modified=False,
            status_code=None,
            content_type=None,
            final_url=current_url,
            redirected=redirected,
            etag=None,
            last_modified=None,
            body=b"",
            error=f"Network error: {type(exc).__name__}",
        )


def verify_and_test_source(source: Source) -> dict:
    """Verify a feed endpoint thoroughly and update the source's verification/health fields."""
    now = datetime.now(timezone.utc)
    if not source.feed_url or not source.feed_url.strip():
        source.last_verified_at = now
        source.status = "unverified"
        source.enabled = False
        source.last_error = "No RSS/Atom feed URL configured."
        source.save()
        return {
            "source_id": source.id,
            "ok": False,
            "status": "unverified",
            "http_status": None,
            "content_type": None,
            "final_url": None,
            "redirected": False,
            "feed_format": None,
            "article_count": 0,
            "has_titles": False,
            "has_urls": False,
            "has_dates": False,
            "most_recent_published_at": None,
            "diagnostic": "No RSS/Atom feed URL configured.",
        }

    fetch = safe_fetch_url(source.feed_url)
    source.last_verified_at = now
    source.last_http_status = fetch.status_code

    if not fetch.ok:
        source.status = "error"
        source.last_error = fetch.error or "Feed request failed."
        source.save()
        return {
            "source_id": source.id,
            "ok": False,
            "status": "error",
            "http_status": fetch.status_code,
            "content_type": fetch.content_type,
            "final_url": fetch.final_url,
            "redirected": fetch.redirected,
            "feed_format": None,
            "article_count": 0,
            "has_titles": False,
            "has_urls": False,
            "has_dates": False,
            "most_recent_published_at": None,
            "diagnostic": source.last_error,
        }

    parsed: ParsedFeedResult = parse_feed_bytes(fetch.body, base_url=fetch.final_url)
    if not parsed.valid:
        source.status = "error"
        source.last_error = parsed.error or "Invalid RSS/Atom feed."
        source.save()
        return {
            "source_id": source.id,
            "ok": False,
            "status": "error",
            "http_status": fetch.status_code,
            "content_type": fetch.content_type,
            "final_url": fetch.final_url,
            "redirected": fetch.redirected,
            "feed_format": None,
            "article_count": 0,
            "has_titles": False,
            "has_urls": False,
            "has_dates": False,
            "most_recent_published_at": None,
            "diagnostic": source.last_error,
        }

    entries = parsed.entries
    article_count = len(entries)
    has_titles = any(bool(e.title) for e in entries)
    has_urls = any(bool(e.original_url) for e in entries)
    dates = [e.published_at for e in entries if e.published_at is not None]
    has_dates = len(dates) > 0
    most_recent = max(dates) if dates else None

    if article_count == 0:
        source.status = "error"
        source.last_error = "Feed parsed successfully but returned 0 valid articles."
        source.save()
        return {
            "source_id": source.id,
            "ok": False,
            "status": "error",
            "http_status": fetch.status_code,
            "content_type": fetch.content_type,
            "final_url": fetch.final_url,
            "redirected": fetch.redirected,
            "feed_format": parsed.feed_format,
            "article_count": 0,
            "has_titles": False,
            "has_urls": False,
            "has_dates": False,
            "most_recent_published_at": None,
            "diagnostic": source.last_error,
        }

    if parsed.feed_format:
        source.feed_type = parsed.feed_format
    source.status = "active" if source.enabled else "disabled"
    source.last_error = None
    source.save()

    return {
        "source_id": source.id,
        "ok": True,
        "status": source.status,
        "http_status": fetch.status_code,
        "content_type": fetch.content_type,
        "final_url": fetch.final_url,
        "redirected": fetch.redirected,
        "feed_format": parsed.feed_format,
        "article_count": article_count,
        "has_titles": has_titles,
        "has_urls": has_urls,
        "has_dates": has_dates,
        "most_recent_published_at": most_recent.isoformat() if most_recent else None,
        "diagnostic": f"Verified {parsed.feed_format.upper()} feed with {article_count} articles.",
    }


def fetch_and_ingest_source(source: Source) -> tuple[int, str | None]:
    """Fetch, parse, deduplicate, and persist articles for a single enabled source."""
    now = datetime.now(timezone.utc)
    source.last_fetched_at = now

    if not source.feed_url or not source.feed_url.strip():
        source.status = "unverified"
        source.last_error = "No RSS/Atom feed URL configured."
        source.save()
        return 0, source.last_error

    fetch = safe_fetch_url(
        source.feed_url,
        etag=source.etag,
        last_modified=source.last_modified,
    )
    source.last_http_status = fetch.status_code

    if not fetch.ok:
        source.status = "error"
        source.last_error = fetch.error or "Fetch failed."
        source.save()
        return 0, source.last_error

    if fetch.not_modified:
        source.status = "active"
        source.last_successful_fetch_at = now
        source.last_error = None
        source.save()
        return 0, None

    parsed = parse_feed_bytes(
        fetch.body,
        base_url=fetch.final_url,
        max_items=settings.FEED_MAX_ITEMS_PER_SOURCE,
    )
    if not parsed.valid:
        source.status = "error"
        source.last_error = parsed.error or "Invalid feed payload."
        source.save()
        return 0, source.last_error

    added_count = 0
    with transaction.atomic():
        for entry in parsed.entries:
            existing = find_existing_article(
                source_id=source.id,
                guid=entry.guid,
                canonical_url=entry.canonical_url,
                normalized_title=entry.normalized_title,
                published_at=entry.published_at,
            )
            if existing:
                ArticleSource.objects.get_or_create(
                    article=existing,
                    source=source,
                    defaults={"discovered_at": now},
                )
                continue

            article = Article.objects.create(
                source=source,
                category=source.category,
                title=entry.title,
                normalized_title=entry.normalized_title,
                original_url=entry.original_url,
                canonical_url=entry.canonical_url,
                description=entry.description,
                excerpt=entry.excerpt,
                guid=entry.guid,
                publisher_name=source.name,
                published_at=entry.published_at,
                fetched_at=now,
            )
            ArticleSource.objects.get_or_create(
                article=article,
                source=source,
                defaults={"discovered_at": now},
            )
            added_count += 1

        if parsed.feed_format:
            source.feed_type = parsed.feed_format
        source.etag = fetch.etag
        source.last_modified = fetch.last_modified
        source.last_successful_fetch_at = now
        source.last_verified_at = now
        source.status = "active"
        source.last_error = None
        source.save()

    return added_count, None
