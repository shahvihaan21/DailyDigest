import json
from pathlib import Path
from django.conf import settings
from django.db import transaction

from digest.models import AppSetting, Category, Source


def seed_database(seed_path: str | Path | None = None) -> None:
    """Idempotently seed categories, sources from data/sources.json, and default app settings."""
    path = Path(seed_path or settings.SOURCES_SEED_PATH)

    with transaction.atomic():
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))

            for cat_data in payload.get("categories", []):
                Category.objects.get_or_create(
                    id=cat_data["id"],
                    defaults={
                        "name": cat_data["name"],
                        "description": cat_data.get("description", ""),
                        "sort_order": cat_data.get("sort_order", 0),
                    },
                )

            for src_data in payload.get("sources", []):
                if not Source.objects.filter(id=src_data["id"]).exists():
                    enabled = bool(src_data.get("enabled", False))
                    status = src_data.get("status", "unverified")
                    if status == "active" and not enabled:
                        status = "disabled"
                    Source.objects.create(
                        id=src_data["id"],
                        name=src_data["name"],
                        homepage_url=src_data.get("homepage_url", ""),
                        feed_url=src_data.get("feed_url", ""),
                        category_id=src_data["category_id"],
                        feed_type=src_data.get("feed_type", "rss"),
                        source_type=src_data.get("source_type", "editorial"),
                        language=src_data.get("language", "en"),
                        country=src_data.get("country", ""),
                        enabled=enabled,
                        status=status,
                        notes=src_data.get("notes", ""),
                    )

        AppSetting.objects.get_or_create(
            id=1,
            defaults={
                "user_name": "",
                "refresh_interval_minutes": settings.DEFAULT_REFRESH_INTERVAL_MINUTES,
                "default_sort": "newest",
                "date_format": "relative",
                "default_category": "all",
                "article_opening_behavior": "new_tab",
                "excerpt_style": "concise",
            },
        )
