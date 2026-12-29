from calendar import timegm
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urljoin

import feedparser

from backend.app.services.deduplication import canonicalize_url, normalize_title
from backend.app.services.security import make_word_excerpt, sanitize_html_to_text


@dataclass
class ParsedEntry:
    title: str
    normalized_title: str
    original_url: str
    canonical_url: str
    description: str | None
    excerpt: str | None
    guid: str | None
    published_at: datetime | None


@dataclass
class ParsedFeedResult:
    valid: bool
    feed_format: str | None
    feed_title: str | None
    entries: list[ParsedEntry] = field(default_factory=list)
    error: str | None = None


def _parse_datetime(entry: dict) -> datetime | None:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        struct = entry.get(key)
        if struct:
            try:
                ts = timegm(struct)
                return datetime.fromtimestamp(ts, tz=timezone.utc)
            except (ValueError, OverflowError, TypeError):
                continue
    return None


def _extract_description(entry: dict) -> str | None:
    # Prefer summary/description; fall back to short content[0] only if feed omits summary
    raw_summary = entry.get("summary") or entry.get("description")
    if raw_summary:
        cleaned = sanitize_html_to_text(raw_summary)
        if cleaned:
            return cleaned

    content_list = entry.get("content")
    if isinstance(content_list, list) and content_list:
        val = content_list[0].get("value")
        if val:
            cleaned = sanitize_html_to_text(val)
            if cleaned:
                return cleaned
    return None


def _detect_format(version: str | None) -> str | None:
    if not version:
        return None
    v = version.lower()
    if "atom" in v:
        return "atom"
    if "rss" in v or "rdf" in v:
        return "rss"
    return v


def parse_feed_bytes(content: bytes, base_url: str = "", max_items: int = 40) -> ParsedFeedResult:
    """Parse RSS 2.0, RSS 1.0/RDF, or Atom bytes into normalized entries."""
    if not content or not content.strip():
        return ParsedFeedResult(valid=False, feed_format=None, feed_title=None, error="Empty response body.")

    parsed = feedparser.parse(content)
    feed_format = _detect_format(getattr(parsed, "version", None))
    raw_entries = getattr(parsed, "entries", []) or []

    # Reject malformed XML that failed to produce any usable entries
    if getattr(parsed, "bozo", False) and not raw_entries:
        exc = getattr(parsed, "bozo_exception", None)
        return ParsedFeedResult(
            valid=False,
            feed_format=None,
            feed_title=None,
            error=f"Malformed XML/feed: {exc or 'unparseable document'}",
        )

    if not feed_format and not raw_entries:
        return ParsedFeedResult(
            valid=False,
            feed_format=None,
            feed_title=None,
            error="Response is not a recognized RSS or Atom feed.",
        )

    feed_title = sanitize_html_to_text(parsed.feed.get("title")) if hasattr(parsed, "feed") else None
    normalized_entries: list[ParsedEntry] = []

    for raw in raw_entries[:max_items]:
        raw_title = sanitize_html_to_text(raw.get("title"))
        raw_link = (raw.get("link") or "").strip()
        if not raw_link and isinstance(raw.get("links"), list):
            for link_obj in raw["links"]:
                href = (link_obj.get("href") or "").strip()
                if href and link_obj.get("rel") in (None, "alternate"):
                    raw_link = href
                    break

        if raw_link and base_url:
            raw_link = urljoin(base_url, raw_link)

        # Skip entries missing essential headline or valid HTTP(S) URL
        if not raw_title or not raw_link:
            continue
        if not raw_link.lower().startswith(("http://", "https://")):
            continue

        guid = (raw.get("id") or raw.get("guid") or "").strip() or None
        description = _extract_description(raw)
        excerpt = make_word_excerpt(description, max_words=15) if description else None
        published_at = _parse_datetime(raw)
        canon_url = canonicalize_url(raw_link) or raw_link

        normalized_entries.append(
            ParsedEntry(
                title=raw_title[:590],
                normalized_title=normalize_title(raw_title)[:590],
                original_url=raw_link[:1190],
                canonical_url=canon_url[:1190],
                description=description,
                excerpt=excerpt,
                guid=guid[:590] if guid else None,
                published_at=published_at,
            )
        )

    if getattr(parsed, "bozo", False) and not normalized_entries:
        exc = getattr(parsed, "bozo_exception", None)
        return ParsedFeedResult(
            valid=False,
            feed_format=None,
            feed_title=None,
            error=f"Malformed XML/feed: {exc or 'unparseable document'}",
        )

    return ParsedFeedResult(
        valid=True,
        feed_format=feed_format or "rss",
        feed_title=feed_title,
        entries=normalized_entries,
        error=None,
    )
