from datetime import datetime, timedelta, timezone

from backend.app.models.models import Article, Source
from backend.app.services.deduplication import (
    canonicalize_url,
    find_existing_article,
    normalize_title,
)


def test_canonicalize_url_strips_tracking_and_trailing_slash():
    url1 = "https://www.Example.com/news/story/?utm_source=twitter&id=42&fbclid=abc#section"
    url2 = "https://example.com/news/story?id=42"
    assert canonicalize_url(url1) == canonicalize_url(url2) == "https://example.com/news/story?id=42"


def test_deduplication_guid_url_and_title_boundaries(test_db):
    db, _, _ = test_db
    other_source = Source(
        id="second-tech",
        name="Second Tech",
        category_id="technology-ai",
        homepage_url="https://second.example.com/",
        feed_url="https://second.example.com/rss",
        enabled=True,
        status="active",
    )
    db.add(other_source)
    db.commit()

    now = datetime.now(timezone.utc)
    article = Article(
        source_id="sample-tech",
        category_id="technology-ai",
        title="Central Banks Review Cross-Border Payment Rails",
        normalized_title=normalize_title("Central Banks Review Cross-Border Payment Rails"),
        original_url="https://example.com/payments?utm_medium=rss",
        canonical_url="https://example.com/payments",
        guid="global-guid-00012345",
        publisher_name="Sample Tech Feed",
        published_at=now,
    )
    db.add(article)
    db.commit()

    # 1. Match by GUID
    assert (
        find_existing_article(
            db,
            source_id="second-tech",
            guid="global-guid-00012345",
            canonical_url="https://other.example.com/different",
            normalized_title="completely different headline",
            published_at=now,
        ).id
        == article.id
    )

    # 2. Match by canonical URL
    assert (
        find_existing_article(
            db,
            source_id="second-tech",
            guid=None,
            canonical_url="https://example.com/payments",
            normalized_title="different syndicated headline",
            published_at=now,
        ).id
        == article.id
    )

    # 3. Match by substantial normalized title within 48h
    assert (
        find_existing_article(
            db,
            source_id="second-tech",
            guid=None,
            canonical_url="https://second.example.com/payments-copy",
            normalized_title=normalize_title("Central Banks Review Cross-Border Payment Rails!"),
            published_at=now - timedelta(hours=6),
        ).id
        == article.id
    )

    # 4. Do NOT collapse identical substantial titles published weeks apart across different sources
    assert (
        find_existing_article(
            db,
            source_id="second-tech",
            guid=None,
            canonical_url="https://second.example.com/payments-later",
            normalized_title=normalize_title("Central Banks Review Cross-Border Payment Rails"),
            published_at=now - timedelta(days=14),
        )
        is None
    )
