import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.models.models import AppSetting, Category, Source


def seed_database(db: Session, seed_path: str | None = None) -> None:
    """Idempotently seed categories, sources from data/sources.json, and default app settings."""
    settings = get_settings()
    path = Path(seed_path or settings.sources_seed_path)

    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))

        for cat_data in payload.get("categories", []):
            existing_cat = db.get(Category, cat_data["id"])
            if not existing_cat:
                db.add(
                    Category(
                        id=cat_data["id"],
                        name=cat_data["name"],
                        description=cat_data.get("description", ""),
                        sort_order=cat_data.get("sort_order", 0),
                    )
                )
        db.flush()

        for src_data in payload.get("sources", []):
            existing_src = db.get(Source, src_data["id"])
            if not existing_src:
                enabled = bool(src_data.get("enabled", False))
                status = src_data.get("status", "unverified")
                # Enforce rule: never display untested sources as active on seed
                if status == "active" and not enabled:
                    status = "disabled"
                db.add(
                    Source(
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
                )

    existing_settings = db.execute(select(AppSetting).where(AppSetting.id == 1)).scalar_one_or_none()
    if not existing_settings:
        db.add(
            AppSetting(
                id=1,
                user_name="",
                refresh_interval_minutes=settings.default_refresh_interval_minutes,
                default_sort="newest",
                date_format="relative",
                default_category="all",
                article_opening_behavior="new_tab",
                excerpt_style="concise",
            )
        )

    db.commit()
