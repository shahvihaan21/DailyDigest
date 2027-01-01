import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from digest.models import Article


TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "dclid",
    "mc_cid",
    "mc_eid",
    "ocid",
    "ncid",
    "cmpid",
    "ref",
    "ref_src",
}


def canonicalize_url(url: str) -> str:
    """Normalize article URL by removing fragments and common tracking query parameters."""
    cleaned = (url or "").strip()
    if not cleaned:
        return ""

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]

    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    filtered_query.sort(key=lambda item: item[0])
    query_str = urlencode(filtered_query)

    return urlunparse((scheme, netloc, path, "", query_str, ""))


def normalize_title(title: str) -> str:
    """Produce a normalized title key for fallback duplicate checks."""
    lowered = (title or "").lower().strip()
    alnum = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", alnum).strip()


def find_existing_article(
    *,
    source_id: str,
    guid: str | None,
    canonical_url: str,
    normalized_title: str,
    published_at: datetime | None,
) -> Article | None:
    """
    Detect duplicate articles using:
    1. Feed GUID (same source, or globally when GUID is non-trivial)
    2. Canonical URL
    3. Normalized title fallback (for substantial titles published within 48h)
    """
    if guid:
        existing_same = Article.objects.filter(source_id=source_id, guid=guid).first()
        if existing_same:
            return existing_same

        if len(guid) >= 12:
            existing_global = Article.objects.filter(guid=guid).first()
            if existing_global:
                return existing_global

    if canonical_url:
        existing_url = Article.objects.filter(canonical_url=canonical_url).first()
        if existing_url:
            return existing_url

    if normalized_title and len(normalized_title) >= 24:
        candidates = Article.objects.filter(normalized_title=normalized_title)
        for candidate in candidates:
            if candidate.source_id == source_id:
                return candidate
            if published_at and candidate.published_at:
                cand_pub = (
                    candidate.published_at.replace(tzinfo=timezone.utc)
                    if candidate.published_at.tzinfo is None
                    else candidate.published_at
                )
                curr_pub = (
                    published_at.replace(tzinfo=timezone.utc)
                    if published_at.tzinfo is None
                    else published_at
                )
                if abs((curr_pub - cand_pub).total_seconds()) <= timedelta(hours=48).total_seconds():
                    return candidate
            elif published_at is None or candidate.published_at is None:
                return candidate

    return None
